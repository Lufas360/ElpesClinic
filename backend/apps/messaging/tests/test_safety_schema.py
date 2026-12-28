import uuid

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor

from apps.messaging.api.serializers import ConversationSerializer, MessageSerializer
from apps.messaging.models import ChannelAccount, ChannelIdentity, Conversation, Message


def conversation():
    account = ChannelAccount(provider="WHATSAPP", external_account_id="fictional-account")
    identity = ChannelIdentity(channel_account=account, external_identity_id="fictional-person")
    return Conversation(channel_identity=identity)


def test_conversation_response_exposes_its_unread_revision():
    thread = conversation()
    assert ConversationSerializer(thread).data["unread_revision"] == 0
    thread.unread_count, thread.unread_revision = 2, 7
    data = ConversationSerializer(thread).data
    assert (data["unread_count"], data["unread_revision"]) == (2, 7)


def test_negative_unread_revision_is_invalid():
    field = Conversation._meta.get_field("unread_revision")
    with pytest.raises(ValidationError):
        field.clean(-1, conversation())


def test_unknown_outbound_outcome_is_valid_and_visible_in_the_contract():
    assert Message.State("UNKNOWN") is Message.State.UNKNOWN
    outgoing = Message(
        direction="OUTBOUND", state="UNKNOWN", client_request_key=uuid.uuid4(), body="Test reply"
    )
    Message._meta.get_field("state").clean(outgoing.state, outgoing)
    assert MessageSerializer(outgoing).data["state"] == "UNKNOWN"
    assert MessageSerializer(outgoing).data["follow_up"] is None
    assert "UNKNOWN" in MessageSerializer().fields["state"].choices


@pytest.mark.django_db
def test_revision_constraint_and_inbound_constraint_remain_enforced():
    thread = conversation()
    thread.channel_identity.channel_account.save()
    thread.channel_identity.save()
    thread.save()
    thread.refresh_from_db()
    assert thread.unread_revision == 0
    thread.unread_revision = 4
    thread.save(update_fields=["unread_revision"])
    thread.refresh_from_db()
    assert (thread.unread_count, ConversationSerializer(thread).data["unread_revision"]) == (0, 4)
    with transaction.atomic(), pytest.raises(IntegrityError):
        Conversation.objects.filter(pk=thread.pk).update(unread_revision=-1)
    with transaction.atomic(), pytest.raises(IntegrityError):
        Message.objects.create(
            conversation=thread,
            channel_account=thread.channel_identity.channel_account,
            direction="INBOUND",
            state="UNKNOWN",
        )


@pytest.mark.django_db
def test_unknown_outbound_keeps_request_and_provider_id_constraints():
    thread = conversation()
    account = thread.channel_identity.channel_account
    account.save()
    thread.channel_identity.save()
    thread.save()
    values = {
        "conversation": thread,
        "channel_account": account,
        "direction": "OUTBOUND",
        "state": "UNKNOWN",
    }
    with transaction.atomic(), pytest.raises(IntegrityError):
        Message.objects.create(**values)
    key = uuid.uuid4()
    outgoing = Message.objects.create(
        **values, client_request_key=key, provider_message_id="test.1"
    )
    outgoing.refresh_from_db()
    assert outgoing.state == "UNKNOWN"
    with transaction.atomic(), pytest.raises(IntegrityError):
        Message.objects.create(**values, client_request_key=key)
    with transaction.atomic(), pytest.raises(IntegrityError):
        Message.objects.create(
            **values, client_request_key=uuid.uuid4(), provider_message_id="test.1"
        )


@pytest.mark.django_db(transaction=True)
def test_safety_migration_preserves_existing_rows_and_downgrades_unknown_honestly():
    before = [("messaging", "0001_initial")]
    after = [("messaging", "0002_message_safety_state")]
    executor = MigrationExecutor(connection)
    leaves = executor.loader.graph.leaf_nodes()
    try:
        executor.migrate(before)
        old = executor.loader.project_state(before).apps
        account = old.get_model("messaging", "ChannelAccount").objects.create(
            provider="WHATSAPP", external_account_id="fictional-account", label="Test account"
        )
        identity = old.get_model("messaging", "ChannelIdentity").objects.create(
            channel_account=account, external_identity_id="fictional-person"
        )
        thread = old.get_model("messaging", "Conversation").objects.create(
            channel_identity=identity, unread_count=5
        )
        originals = {}
        for state in ["RECEIVED", "PENDING", "SENT", "DELIVERED", "READ", "FAILED"]:
            message = old.get_model("messaging", "Message").objects.create(
                conversation=thread,
                channel_account=account,
                direction="INBOUND" if state == "RECEIVED" else "OUTBOUND",
                state=state,
                client_request_key=None if state == "RECEIVED" else uuid.uuid4(),
                provider_message_id=f"test.{state}",
                body="Test reply",
                error_code="test_marker",
            )
            originals[message.pk] = (
                message.state,
                message.client_request_key,
                message.provider_message_id,
                message.error_code,
            )
        executor = MigrationExecutor(connection)
        executor.migrate(after)
        new = executor.loader.project_state(after).apps
        updated = new.get_model("messaging", "Conversation").objects.get(pk=thread.pk)
        assert (updated.unread_count, updated.unread_revision) == (5, 0)
        messages = new.get_model("messaging", "Message").objects
        assert {
            row.pk: (row.state, row.client_request_key, row.provider_message_id, row.error_code)
            for row in messages.all()
        } == originals
        ambiguous_ids = []
        for error in [None, "", "provider_unavailable"]:
            ambiguous = messages.create(
                conversation_id=thread.pk,
                channel_account_id=account.pk,
                direction="OUTBOUND",
                state="UNKNOWN",
                client_request_key=uuid.uuid4(),
                error_code=error,
                body="Test reply",
            )
            ambiguous_ids.append(ambiguous.pk)
        MigrationExecutor(connection).migrate(before)
        downgraded = old.get_model("messaging", "Message").objects
        for pk in ambiguous_ids:
            reverted = downgraded.get(pk=pk)
            assert (reverted.state, reverted.error_code) == ("PENDING", "dispatch_outcome_unknown")
            assert reverted.body == "Test reply"
        assert {
            row.pk: (row.state, row.client_request_key, row.provider_message_id, row.error_code)
            for row in downgraded.filter(pk__in=originals)
        } == originals
        MigrationExecutor(connection).migrate(after)
        assert (
            list(messages.filter(pk__in=ambiguous_ids).values_list("state", "error_code"))
            == [("PENDING", "dispatch_outcome_unknown")] * 3
        )
    finally:
        MigrationExecutor(connection).migrate(leaves)
