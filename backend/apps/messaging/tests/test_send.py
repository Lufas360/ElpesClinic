import uuid
from datetime import UTC, datetime, timedelta

import pytest
import time_machine

from apps.contacts.models import ConsentRecord
from apps.core.errors import DomainError
from apps.integrations import providers
from apps.integrations.errors import ProviderRejected, ProviderUnavailable
from apps.integrations.meta import FakeMessaging
from apps.messaging.models import (
    ChannelAccount,
    ChannelIdentity,
    Conversation,
    Message,
    MessageEvent,
)
from apps.messaging.services import _claim_delivery, check_reply, send_message

pytestmark = pytest.mark.django_db
NOW = datetime(2026, 9, 24, 9, 0, tzinfo=UTC)


@pytest.fixture
def fake(monkeypatch):
    messaging = FakeMessaging(now=lambda: NOW)
    monkeypatch.setattr(providers, "messaging", lambda: messaging)
    return messaging


@pytest.fixture
def thread(contact):
    account = ChannelAccount.objects.create(
        provider="WHATSAPP", external_account_id="pn1", label="Receção"
    )
    identity = ChannelIdentity.objects.create(
        channel_account=account, external_identity_id="351910000001"
    )
    return Conversation.objects.create(
        channel_identity=identity,
        last_inbound_at=NOW - timedelta(hours=1),
        last_message_at=NOW - timedelta(hours=1),
        waiting_on="CLINIC",
        unread_count=1,
    )


def send(client, thread, body="Temos vaga amanhã às 10h.", key=None):
    return client.post(
        f"/api/v1/conversations/{thread.id}/messages",
        {"body": body, "client_request_key": str(key or uuid.uuid4())},
        content_type="application/json",
    )


def opt_out(contact, decision="WITHDRAWN"):
    ConsentRecord.objects.create(
        contact=contact, purpose="MESSAGING", decision=decision, policy_version="1", source="STAFF"
    )


@pytest.mark.parametrize(
    ("since", "template", "allowed"),
    [
        (timedelta(hours=23, minutes=59), False, True),
        (timedelta(hours=24), False, False),  # the boundary counts as closed
        (None, False, False),
        (timedelta(hours=30), True, True),
    ],
)
def test_free_text_needs_the_24_hour_window_and_templates_do_not(thread, since, template, allowed):
    thread.last_inbound_at = NOW - since if since else None

    if allowed:
        check_reply(conversation=thread, now=NOW, template=template)
    else:
        with pytest.raises(DomainError) as refused:
            check_reply(conversation=thread, now=NOW, template=template)
        assert refused.value.detail["code"] == "template_required"


@pytest.mark.parametrize("template", [False, True])
def test_an_opted_out_contact_is_refused_whatever_the_window(thread, contact, template):
    ChannelIdentity.objects.filter(id=thread.channel_identity_id).update(
        contact=contact, link_state="LINKED"
    )
    thread.refresh_from_db()
    opt_out(contact)

    with pytest.raises(DomainError) as refused:
        check_reply(conversation=thread, now=NOW, template=template)
    assert refused.value.detail["code"] == "opted_out"


def test_a_later_grant_lifts_the_opt_out(thread, contact):
    ChannelIdentity.objects.filter(id=thread.channel_identity_id).update(
        contact=contact, link_state="LINKED"
    )
    thread.refresh_from_db()
    with time_machine.travel(NOW - timedelta(days=1), tick=False):
        opt_out(contact)
    opt_out(contact, decision="GRANTED")

    check_reply(conversation=thread, now=NOW)


def test_staff_reply_inside_the_window_is_sent_once(staff_client, staff, thread, fake):
    response = send(staff_client, thread)

    assert response.status_code == 201
    body = response.json()
    assert (body["direction"], body["state"], body["error_code"]) == ("OUTBOUND", "SENT", None)
    message = Message.objects.get(direction="OUTBOUND")
    assert (message.sent_by, message.provider_message_id) == (
        staff,
        fake.sent[message.client_request_key].provider_message_id,
    )
    thread.refresh_from_db()
    assert (thread.waiting_on, thread.last_message_at) == ("CONTACT", NOW)
    assert fake.outbox == [{"to": "351910000001", "body": "Temos vaga amanhã às 10h."}]


def test_a_repeated_key_returns_the_same_message_without_resending(staff_client, thread, fake):
    key = uuid.uuid4()

    first = send(staff_client, thread, key=key).json()
    second = send(staff_client, thread, key=key).json()

    assert first == second
    assert len(fake.outbox) == 1
    assert Message.objects.filter(direction="OUTBOUND").count() == 1


def test_a_reused_key_with_other_text_or_conversation_is_409(staff_client, thread, fake):
    key = uuid.uuid4()
    send(staff_client, thread, key=key)
    other_identity = ChannelIdentity.objects.create(
        channel_account=thread.channel_identity.channel_account, external_identity_id="351900000002"
    )
    other = Conversation.objects.create(channel_identity=other_identity, last_inbound_at=NOW)

    assert send(staff_client, thread, body="Outro texto", key=key).status_code == 409
    assert send(staff_client, other, key=key).status_code == 409
    assert len(fake.outbox) == 1


@pytest.mark.parametrize("reason", ["window", "opted_out"])
def test_refused_replies_never_reach_the_provider(staff_client, thread, contact, fake, reason):
    if reason == "window":
        Conversation.objects.filter(id=thread.id).update(last_inbound_at=NOW - timedelta(days=2))
    else:
        ChannelIdentity.objects.filter(id=thread.channel_identity_id).update(
            contact=contact, link_state="LINKED"
        )
        opt_out(contact)

    response = send(staff_client, thread)

    assert response.status_code == 400
    assert response.json()["error"]["code"] == (
        "template_required" if reason == "window" else "opted_out"
    )
    assert fake.outbox == []
    assert not Message.objects.filter(direction="OUTBOUND").exists()


class Failing(FakeMessaging):
    def __init__(self, error):
        super().__init__(now=lambda: NOW)
        self.error, self.calls = error, 0

    def send_text(self, **kwargs):
        self.calls += 1
        if self.error:
            raise self.error
        return super().send_text(**kwargs)


def test_a_rejected_send_is_failed_and_the_conversation_still_waits_on_the_clinic(
    staff_client, thread, monkeypatch
):
    monkeypatch.setattr(providers, "messaging", lambda: Failing(ProviderRejected("nope")))

    body = send(staff_client, thread).json()

    assert (body["state"], body["error_code"]) == ("FAILED", "provider_rejected")
    thread.refresh_from_db()
    assert thread.waiting_on == "CLINIC"


def test_an_ambiguous_send_is_unknown_and_never_retried_with_the_same_key(
    staff_client, thread, monkeypatch
):
    provider = Failing(ProviderUnavailable("timeout"))
    monkeypatch.setattr(providers, "messaging", lambda: provider)
    key = uuid.uuid4()

    first_response = send(staff_client, thread, key=key)
    first = first_response.json()
    message_before_retry = Message.objects.get(id=first["id"])
    thread.refresh_from_db()
    conversation_before_retry = (thread.waiting_on, thread.last_message_at)
    provider.error = None
    retry_response = send(staff_client, thread, key=key)
    retried = retry_response.json()

    assert first_response.status_code == retry_response.status_code == 201
    assert (first["state"], first["error_code"]) == ("UNKNOWN", "provider_unavailable")
    assert retried == first
    assert provider.calls == 1
    assert provider.outbox == []
    message_before_retry.refresh_from_db()
    thread.refresh_from_db()
    assert (message_before_retry.state, message_before_retry.error_code) == (
        "UNKNOWN",
        "provider_unavailable",
    )
    assert (thread.waiting_on, thread.last_message_at) == conversation_before_retry


def test_an_ambiguous_send_is_not_retried_after_an_opt_out(
    staff_client, thread, contact, monkeypatch
):
    provider = Failing(ProviderUnavailable("timeout"))
    monkeypatch.setattr(providers, "messaging", lambda: provider)
    ChannelIdentity.objects.filter(id=thread.channel_identity_id).update(
        contact=contact, link_state="LINKED"
    )
    key = uuid.uuid4()
    first = send(staff_client, thread, key=key)
    opt_out(contact)
    provider.error = None

    response = send(staff_client, thread, key=key)

    assert first.status_code == response.status_code == 201
    assert response.json() == first.json()
    assert provider.calls == 1
    assert Message.objects.get(direction="OUTBOUND").state == "UNKNOWN"


def test_an_in_flight_request_key_is_not_delivered_twice(staff, thread, fake):
    key = uuid.uuid4()
    first = Message.objects.create(
        conversation=thread,
        channel_account=thread.channel_identity.channel_account,
        direction="OUTBOUND",
        body="Temos vaga amanhã às 10h.",
        state="PENDING",
        client_request_key=key,
        sent_by=staff,
    )
    assert _claim_delivery(message=first)

    duplicate = send_message(
        conversation=thread,
        body="Temos vaga amanhã às 10h.",
        client_request_key=key,
        actor=staff,
    )

    assert (duplicate.id, duplicate.state, duplicate.error_code) == (
        first.id,
        "PENDING",
        "dispatch_in_progress",
    )
    assert fake.outbox == []


def test_a_reply_that_arrives_during_the_send_keeps_the_clinic_waiting(
    staff_client, thread, monkeypatch
):
    class Replying(FakeMessaging):
        def send_text(self, **kwargs):
            Conversation.objects.filter(id=thread.id).update(
                last_inbound_at=NOW + timedelta(seconds=1)
            )
            return super().send_text(**kwargs)

    monkeypatch.setattr(providers, "messaging", lambda: Replying(now=lambda: NOW))

    assert send(staff_client, thread).json()["state"] == "SENT"
    thread.refresh_from_db()
    assert thread.waiting_on == "CLINIC"


def test_a_key_created_concurrently_is_reused(staff_client, thread, fake, monkeypatch):
    from apps.messaging import services

    key = uuid.uuid4()
    real_filter = Message.objects.filter

    def racing_filter(*args, **kwargs):
        if kwargs.get("client_request_key") == key and not racing_filter.done:
            racing_filter.done = True
            Message.objects.create(
                conversation=thread,
                channel_account=thread.channel_identity.channel_account,
                direction="OUTBOUND",
                body="Temos vaga amanhã às 10h.",
                state="PENDING",
                client_request_key=key,
            )
            return Message.objects.none()
        return real_filter(*args, **kwargs)

    racing_filter.done = False
    monkeypatch.setattr(services.Message.objects, "filter", racing_filter)

    body = send(staff_client, thread, key=key).json()

    assert body["state"] == "SENT"
    assert Message.objects.filter(client_request_key=key).count() == 1
    assert len(fake.outbox) == 1


def test_status_events_that_arrived_before_the_send_was_saved_are_applied(
    staff_client, thread, fake
):
    key = uuid.uuid4()
    provider_id = fake._send(key, {"to": "x"}).provider_message_id  # Meta answered, we did not
    fake.outbox.clear()
    MessageEvent.objects.create(
        channel_account=thread.channel_identity.channel_account,
        provider_message_id=provider_id,
        event_key=f"{provider_id}:DELIVERED",
        event_type="DELIVERED",
        occurred_at=NOW,
    )

    body = send(staff_client, thread, key=key).json()

    assert body["state"] == "DELIVERED"
    assert MessageEvent.objects.get().message_id == uuid.UUID(body["id"])


def test_signed_out_staff_cannot_send(client, thread, fake):
    assert send(client, thread).status_code == 401
    assert fake.outbox == []
