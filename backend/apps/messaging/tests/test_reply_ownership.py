import threading
import uuid
from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.db import connections, transaction
from django.test import Client
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied

from apps.integrations import providers
from apps.integrations.meta import FakeMessaging
from apps.messaging.models import ChannelAccount, ChannelIdentity, Conversation, Message
from apps.messaging.services import release_conversation, send_message

pytestmark = pytest.mark.django_db


@pytest.fixture
def fake(monkeypatch):
    messaging = FakeMessaging(now=timezone.now)
    monkeypatch.setattr(providers, "messaging", lambda provider=None: messaging)
    return messaging


@pytest.fixture
def conversation(staff):
    account = ChannelAccount.objects.create(
        provider="WHATSAPP", external_account_id="ownership-test", label="Receção"
    )
    identity = ChannelIdentity.objects.create(
        channel_account=account, external_identity_id="351910000099"
    )
    return Conversation.objects.create(
        channel_identity=identity,
        assigned_to=staff,
        last_inbound_at=timezone.now() - timedelta(hours=1),
        waiting_on=Conversation.WaitingOn.CLINIC,
    )


def send(client, conversation, *, key=None):
    return client.post(
        f"/api/v1/conversations/{conversation.id}/messages",
        {"body": "Mensagem de teste.", "client_request_key": str(key or uuid.uuid4())},
        content_type="application/json",
    )


def other_staff_client():
    other = get_user_model().objects.create_user(username="other-staff")
    client = Client()
    client.force_login(other)
    return other, client


def test_an_unassigned_conversation_cannot_start_an_outbound_message(
    staff_client, conversation, fake
):
    Conversation.objects.filter(id=conversation.id).update(assigned_to=None)

    response = send(staff_client, conversation)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "permission_denied"
    assert not Message.objects.filter(direction="OUTBOUND").exists()
    assert fake.outbox == []


def test_only_the_assignee_can_start_an_outbound_message(staff_client, conversation, fake):
    _, other_client = other_staff_client()

    response = send(other_client, conversation)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "permission_denied"
    assert not Message.objects.filter(direction="OUTBOUND").exists()
    assert fake.outbox == []


def test_assignees_can_reply_to_their_respective_conversations(
    staff_client, staff, conversation, fake
):
    other, other_client = other_staff_client()
    identity = ChannelIdentity.objects.create(
        channel_account=conversation.channel_identity.channel_account,
        external_identity_id="351910000098",
    )
    other_conversation = Conversation.objects.create(
        channel_identity=identity,
        assigned_to=other,
        last_inbound_at=timezone.now() - timedelta(hours=1),
    )

    own_response = send(staff_client, conversation)
    other_response = send(other_client, other_conversation)

    assert own_response.status_code == other_response.status_code == 201
    senders = Message.objects.filter(direction="OUTBOUND").values_list("sent_by_id", flat=True)
    assert set(senders) == {
        staff.id,
        other.id,
    }
    assert len(fake.outbox) == 2


def test_original_actor_can_read_an_admitted_request_after_reassignment(
    staff_client, staff, conversation, fake
):
    key = uuid.uuid4()
    first = send(staff_client, conversation, key=key)
    new_owner, _ = other_staff_client()
    Conversation.objects.filter(id=conversation.id).update(assigned_to=new_owner)

    repeated = send(staff_client, conversation, key=key)

    assert first.status_code == repeated.status_code == 201
    assert repeated.json() == first.json()
    assert Message.objects.get(client_request_key=key).sent_by_id == staff.id
    assert len(fake.outbox) == 1


def test_another_staff_member_cannot_reuse_an_admitted_request_key(
    staff_client, conversation, fake
):
    key = uuid.uuid4()
    assert send(staff_client, conversation, key=key).status_code == 201
    _, other_client = other_staff_client()

    repeated = send(other_client, conversation, key=key)

    assert repeated.status_code == 403
    assert repeated.json()["error"]["code"] == "permission_denied"
    assert len(fake.outbox) == 1


@pytest.mark.django_db(transaction=True)
def test_release_wins_the_lock_race_against_a_new_reply(conversation, staff, fake):
    release_has_lock = threading.Event()
    release_can_commit = threading.Event()
    reply_started = threading.Event()
    reply_finished = threading.Event()
    errors = []

    def release():
        try:
            connections.close_all()
            with transaction.atomic():
                locked = Conversation.objects.select_for_update().get(id=conversation.id)
                release_conversation(
                    conversation=locked,
                    expected_assignment_version=locked.assignment_version,
                    actor=staff,
                )
                release_has_lock.set()
                assert release_can_commit.wait(timeout=5)
        except Exception as error:  # asserted below in the originating test thread
            errors.append(error)
        finally:
            connections.close_all()

    def reply():
        try:
            connections.close_all()
            reply_started.set()
            send_message(
                conversation=Conversation.objects.get(id=conversation.id),
                body="Mensagem de teste.",
                client_request_key=uuid.uuid4(),
                actor=staff,
            )
        except Exception as error:  # asserted below in the originating test thread
            errors.append(error)
        finally:
            reply_finished.set()
            connections.close_all()

    release_worker = threading.Thread(target=release)
    release_worker.start()
    assert release_has_lock.wait(timeout=5)
    reply_worker = threading.Thread(target=reply)
    reply_worker.start()
    assert reply_started.wait(timeout=5)
    assert not reply_finished.wait(timeout=0.2)

    release_can_commit.set()
    release_worker.join(timeout=5)
    reply_worker.join(timeout=5)

    assert not release_worker.is_alive()
    assert not reply_worker.is_alive()
    assert len(errors) == 1
    assert isinstance(errors[0], PermissionDenied)
    conversation.refresh_from_db()
    assert conversation.assigned_to is None
    assert not Message.objects.filter(conversation=conversation, direction="OUTBOUND").exists()
    assert fake.outbox == []
