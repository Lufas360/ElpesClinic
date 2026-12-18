import uuid
from datetime import UTC, datetime

import pytest
from django.db import connection
from rest_framework.exceptions import PermissionDenied

from apps.contacts.models import ConsentRecord
from apps.core.errors import ConflictError, DomainError
from apps.integrations import providers
from apps.integrations.errors import ProviderRejected, ProviderUnavailable
from apps.integrations.meta import FakeMessaging
from apps.messaging.models import ChannelAccount, ChannelIdentity, Conversation, Message
from apps.messaging.services import send_message, send_template

pytestmark = pytest.mark.django_db
NOW = datetime(2026, 9, 24, 9, 0, tzinfo=UTC)


@pytest.fixture
def setup(settings, staff, monkeypatch):
    settings.MESSAGING_MOCK_WHATSAPP_TEMPLATES = {
        "fictional-phone": {
            "fictional_booking": {
                "language": "pt_PT",
                "parameter_count": 1,
                "simulated_approval": True,
            }
        }
    }
    account = ChannelAccount.objects.create(
        provider="WHATSAPP", external_account_id="fictional-phone"
    )
    identity = ChannelIdentity.objects.create(
        channel_account=account, external_identity_id="fictional-recipient"
    )
    thread = Conversation.objects.create(
        channel_identity=identity, assigned_to=staff, waiting_on="CLINIC"
    )
    fake = FakeMessaging(now=lambda: NOW)
    monkeypatch.setattr(providers, "messaging", lambda provider=None: fake)
    return thread, fake


def send(thread, staff, key, **overrides):
    return send_template(
        **{
            "conversation": thread,
            "actor": staff,
            "client_request_key": key,
            "template_name": "fictional_booking",
            "language": "pt_PT",
            "parameters": ["Fictional appointment details"],
            **overrides,
        }
    )


def test_template_outside_text_window_is_persisted_and_replayed_once(setup, staff):
    thread, fake = setup
    key = uuid.uuid4()
    first = send(thread, staff, key)
    thread = Conversation.objects.get(id=thread.id)
    retried = send(thread, staff, key)
    assert first.id == retried.id
    assert (first.kind, first.state, first.sent_by_id) == ("TEMPLATE", "SENT", staff.id)
    stored = Message.objects.get(id=first.id)
    assert stored.template_name == "fictional_booking"
    assert stored.template_payload == {
        "language": "pt_PT",
        "parameters": ["Fictional appointment details"],
    }
    assert fake.outbox == [
        {
            "to": "fictional-recipient",
            "template": "fictional_booking",
            "language": "pt_PT",
            "parameters": ["Fictional appointment details"],
        }
    ]
    assert thread.waiting_on == "CONTACT"
    with connection.cursor() as cursor:
        cursor.execute("SELECT template_payload FROM messaging_message WHERE id = %s", [first.id])
        assert b"Fictional appointment details" not in bytes(cursor.fetchone()[0])


@pytest.mark.parametrize("change", [{"parameters": ["changed"]}, {"language": "en_GB"}])
def test_request_key_cannot_change_its_template_payload(setup, staff, settings, change):
    thread, fake = setup
    key = uuid.uuid4()
    send(thread, staff, key)
    # A changed catalog cannot turn the existing request into a different send.
    settings.MESSAGING_MOCK_WHATSAPP_TEMPLATES["fictional-phone"]["fictional_booking"][
        "language"
    ] = change.get("language", "pt_PT")
    with pytest.raises(ConflictError):
        send(thread, staff, key, **change)
    assert len(fake.outbox) == 1


def test_text_request_cannot_reuse_a_template_key(setup, staff):
    thread, fake = setup
    key = uuid.uuid4()
    message = send(thread, staff, key)
    with pytest.raises(ConflictError):
        send_message(conversation=thread, actor=staff, client_request_key=key, body=message.body)
    assert len(fake.outbox) == 1


def test_opt_out_takes_precedence_over_invalid_template_parameters(setup, staff, contact):
    thread, fake = setup
    ChannelIdentity.objects.filter(id=thread.channel_identity_id).update(
        contact=contact, link_state="LINKED"
    )
    ConsentRecord.objects.create(
        contact=contact,
        purpose="MESSAGING",
        decision="WITHDRAWN",
        policy_version="1",
        source="STAFF",
    )
    with pytest.raises(DomainError) as error:
        send(thread, staff, uuid.uuid4(), parameters=[])
    assert error.value.detail["code"] == "opted_out"
    assert fake.outbox == []
    assert not Message.objects.exists()


@pytest.mark.parametrize("reason", ["opt_out", "inactive", "invalid", "not_owner"])
def test_refusal_never_creates_or_dispatches_a_message(setup, staff, contact, reason):
    thread, fake = setup
    if reason == "opt_out":
        ChannelIdentity.objects.filter(id=thread.channel_identity_id).update(
            contact=contact, link_state="LINKED"
        )
        ConsentRecord.objects.create(
            contact=contact,
            purpose="MESSAGING",
            decision="WITHDRAWN",
            policy_version="1",
            source="STAFF",
        )
    elif reason == "inactive":
        ChannelAccount.objects.filter(id=thread.channel_identity.channel_account_id).update(
            is_active=False
        )
    elif reason == "not_owner":
        Conversation.objects.filter(id=thread.id).update(assigned_to=None)
    with pytest.raises((DomainError, PermissionDenied)):
        send(thread, staff, uuid.uuid4(), **({"parameters": []} if reason == "invalid" else {}))
    assert not Message.objects.exists()
    assert fake.outbox == []


@pytest.mark.parametrize(
    "error,state",
    [
        (ProviderRejected("fictional rejection"), "FAILED"),
        (ProviderUnavailable("fictional timeout"), "UNKNOWN"),
    ],
)
def test_provider_failure_is_persisted_without_blind_resend(
    setup, staff, monkeypatch, error, state
):
    thread, fake = setup
    calls = []

    def fail(**kwargs):
        calls.append(kwargs)
        raise error

    monkeypatch.setattr(fake, "send_template", fail)
    key = uuid.uuid4()
    first = send(thread, staff, key)
    assert (first.state, first.error_code) == (state, error.code)
    assert send(thread, staff, key).id == first.id
    assert len(calls) == 1
    thread.refresh_from_db()
    assert thread.waiting_on == "CLINIC"
