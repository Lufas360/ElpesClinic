import uuid
from datetime import UTC, datetime

import pytest
from django.db import IntegrityError, connection, transaction

from apps.contacts.models import Contact
from apps.messaging.models import (
    ChannelAccount,
    ChannelIdentity,
    Conversation,
    Message,
    MessageEvent,
    WebhookDelivery,
)

pytestmark = pytest.mark.django_db
NOW = datetime(2026, 9, 24, 9, 0, tzinfo=UTC)  # R-TIME reference date


@pytest.fixture
def account():
    return ChannelAccount.objects.create(
        provider="WHATSAPP", external_account_id="100000000000001", label="Receção"
    )


@pytest.fixture
def conversation(account):
    identity = ChannelIdentity.objects.create(
        channel_account=account, external_identity_id="351900000001"
    )
    return Conversation.objects.create(channel_identity=identity)


def message(conversation, **fields):
    values = {
        "conversation": conversation,
        "channel_account": conversation.channel_identity.channel_account,
        "direction": "INBOUND",
        "state": "RECEIVED",
        "body": "Olá",
        "sent_at": NOW,
    }
    return Message.objects.create(**{**values, **fields})


def test_external_identity_is_unique_per_account(account):
    ChannelIdentity.objects.create(channel_account=account, external_identity_id="351900000001")

    with pytest.raises(IntegrityError):
        ChannelIdentity.objects.create(channel_account=account, external_identity_id="351900000001")


@pytest.mark.parametrize(("state", "with_contact"), [("LINKED", False), ("UNLINKED", True)])
def test_link_state_matches_the_contact(account, state, with_contact):
    contact = Contact.objects.create(display_name="Inês Teste", source="WHATSAPP")

    with pytest.raises(IntegrityError):
        ChannelIdentity.objects.create(
            channel_account=account,
            external_identity_id="351900000002",
            link_state=state,
            contact=contact if with_contact else None,
        )


def test_one_conversation_per_identity(conversation):
    with pytest.raises(IntegrityError):
        Conversation.objects.create(channel_identity=conversation.channel_identity)


def test_provider_message_ids_are_unique_per_account(conversation):
    message(conversation, provider_message_id="wamid.1")

    with pytest.raises(IntegrityError):
        message(conversation, provider_message_id="wamid.1")


def test_the_same_provider_message_id_on_another_account_is_a_different_message(conversation):
    other = ChannelAccount.objects.create(provider="INSTAGRAM", external_account_id="2", label="IG")
    identity = ChannelIdentity.objects.create(channel_account=other, external_identity_id="ig-1")
    other_conversation = Conversation.objects.create(channel_identity=identity)
    message(conversation, provider_message_id="mid.1")

    assert message(other_conversation, provider_message_id="mid.1", channel_account=other).pk


def test_outbound_messages_need_a_request_key(conversation):
    with transaction.atomic(), pytest.raises(IntegrityError):
        message(conversation, direction="OUTBOUND", state="PENDING")
    message(conversation, direction="OUTBOUND", state="PENDING", client_request_key=uuid.uuid4())


def test_a_request_key_is_used_once(conversation):
    key = uuid.uuid4()
    message(conversation, direction="OUTBOUND", state="PENDING", client_request_key=key)

    with pytest.raises(IntegrityError):
        message(conversation, direction="OUTBOUND", state="PENDING", client_request_key=key)


def test_inbound_messages_are_always_received(conversation):
    with pytest.raises(IntegrityError):
        message(conversation, state="SENT")


def test_a_reply_classification_needs_its_appointment(conversation):
    with pytest.raises(IntegrityError):
        message(conversation, appointment_reply="CONFIRMED")


def test_status_events_are_deduplicated_and_may_precede_their_message(account):
    event = {
        "channel_account": account,
        "event_key": "wamid.9:delivered",
        "event_type": "DELIVERED",
    }
    MessageEvent.objects.create(provider_message_id="wamid.9", occurred_at=NOW, **event)

    with pytest.raises(IntegrityError):
        MessageEvent.objects.create(occurred_at=NOW, **event)


def test_webhook_payloads_are_encrypted_and_deduplicated():
    WebhookDelivery.objects.create(
        provider="META_WHATSAPP", dedupe_key="entry-1", payload={"from": "351900000001"}
    )

    with connection.cursor() as cursor:
        cursor.execute("SELECT payload FROM messaging_webhookdelivery")
        assert b"351900000001" not in bytes(cursor.fetchone()[0])
    with pytest.raises(IntegrityError):
        WebhookDelivery.objects.create(provider="META_WHATSAPP", dedupe_key="entry-1")
