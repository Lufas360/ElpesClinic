import uuid
from datetime import UTC, datetime, timedelta

import pytest
import time_machine

from apps.contacts.models import ConsentRecord
from apps.core.errors import DomainError
from apps.integrations import providers
from apps.integrations.errors import ProviderRejected, ProviderUnavailable
from apps.integrations.meta import (
    FakeInstagramMessaging,
    FakeMessaging,
    FakeMessengerMessaging,
    InstagramAccessProfile,
    InstagramAccountType,
    InstagramMessagePermission,
    MessengerAccessProfile,
    MessengerMessagePermission,
    MessengerPageAvailability,
)
from apps.messaging.models import (
    ChannelAccount,
    ChannelIdentity,
    Conversation,
    Message,
    MessageEvent,
)
from apps.messaging.services import (
    _claim_delivery,
    check_reply,
    reconcile_interrupted_dispatches,
    send_message,
)

pytestmark = pytest.mark.django_db
NOW = datetime(2026, 9, 24, 9, 0, tzinfo=UTC)


@pytest.fixture
def fake(monkeypatch):
    messaging = FakeMessaging(now=lambda: NOW)
    monkeypatch.setattr(providers, "messaging", lambda provider=None: messaging)
    return messaging


@pytest.fixture
def thread(contact, staff):
    account = ChannelAccount.objects.create(
        provider="WHATSAPP", external_account_id="pn1", label="Receção"
    )
    identity = ChannelIdentity.objects.create(
        channel_account=account, external_identity_id="351910000001"
    )
    return Conversation.objects.create(
        channel_identity=identity,
        assigned_to=staff,
        last_inbound_at=NOW - timedelta(hours=1),
        last_message_at=NOW - timedelta(hours=1),
        waiting_on="CLINIC",
        unread_count=1,
    )


@pytest.fixture
def instagram_thread(staff):
    account = ChannelAccount.objects.create(
        provider="INSTAGRAM", external_account_id="ig-clinic-fictional", label="Instagram fictício"
    )
    identity = ChannelIdentity.objects.create(
        channel_account=account, external_identity_id="ig-participant-stable-fictional"
    )
    return Conversation.objects.create(
        channel_identity=identity,
        assigned_to=staff,
        last_inbound_at=NOW - timedelta(hours=23, minutes=59),
        last_message_at=NOW - timedelta(hours=23, minutes=59),
        waiting_on="CLINIC",
        unread_count=1,
    )


@pytest.fixture
def messenger_thread(staff):
    account = ChannelAccount.objects.create(
        provider="MESSENGER", external_account_id="page-fictional-send", label="Página fictícia"
    )
    identity = ChannelIdentity.objects.create(
        channel_account=account,
        external_identity_id="messenger-participant-fictional-send",
    )
    return Conversation.objects.create(
        channel_identity=identity,
        assigned_to=staff,
        last_inbound_at=NOW - timedelta(hours=1),
        last_message_at=NOW - timedelta(hours=1),
        waiting_on="CLINIC",
        unread_count=1,
    )


@pytest.fixture
def frozen_now():
    with time_machine.travel(NOW, tick=False):
        yield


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


def test_case11_instagram_reply_inside_the_inclusive_window_uses_the_stable_participant_id_once(
    staff_client, staff, instagram_thread, monkeypatch
):
    adapter = FakeInstagramMessaging(now=lambda: NOW)
    lookups = []

    def messaging(provider=None):
        lookups.append(provider)
        return adapter

    monkeypatch.setattr(providers, "messaging", messaging)

    response = send(staff_client, instagram_thread)

    assert response.status_code == 201
    body = response.json()
    assert (body["direction"], body["state"], body["error_code"]) == ("OUTBOUND", "SENT", None)
    message = Message.objects.get(id=body["id"])
    assert (message.conversation_id, message.sent_by, message.provider_message_id) == (
        instagram_thread.id,
        staff,
        adapter.sent[message.client_request_key].provider_message_id,
    )
    assert lookups == ["INSTAGRAM"]
    assert adapter.outbox == [
        {"to": "ig-participant-stable-fictional", "body": "Temos vaga amanhã às 10h."}
    ]


def test_case11_instagram_reply_at_exactly_24_hours_is_allowed(
    staff_client, instagram_thread, monkeypatch
):
    instagram_thread.last_inbound_at = NOW - timedelta(hours=24)
    instagram_thread.save(update_fields=["last_inbound_at"])
    adapter = FakeInstagramMessaging(now=lambda: NOW)
    lookups = []
    monkeypatch.setattr(
        providers,
        "messaging",
        lambda provider=None: lookups.append(provider) or adapter,
    )

    response = send(staff_client, instagram_thread)

    assert response.status_code == 201
    assert response.json()["state"] == "SENT"
    assert lookups == ["INSTAGRAM"]
    assert len(adapter.outbox) == 1


@pytest.mark.parametrize(
    ("last_inbound_at", "profile", "error_code"),
    [
        (
            NOW - timedelta(hours=24, seconds=1),
            InstagramAccessProfile(
                account_type=InstagramAccountType.PROFESSIONAL,
                message_permission=InstagramMessagePermission.GRANTED,
            ),
            "instagram_reply_window_expired",
        ),
        (
            NOW - timedelta(hours=1),
            InstagramAccessProfile(
                account_type=InstagramAccountType.PROFESSIONAL,
                message_permission=InstagramMessagePermission.MISSING,
            ),
            "instagram_message_permission_missing",
        ),
    ],
)
def test_case12_instagram_policy_refusal_is_a_stable_failed_message_without_provider_outbox_entry(
    staff_client, instagram_thread, monkeypatch, last_inbound_at, profile, error_code
):
    instagram_thread.last_inbound_at = last_inbound_at
    instagram_thread.save(update_fields=["last_inbound_at"])
    adapter = FakeInstagramMessaging(now=lambda: NOW, access_profile=profile)
    lookups = []
    monkeypatch.setattr(
        providers,
        "messaging",
        lambda provider=None: lookups.append(provider) or adapter,
    )

    response = send(staff_client, instagram_thread)

    assert response.status_code == 201
    body = response.json()
    assert (body["state"], body["error_code"]) == ("FAILED", error_code)
    instagram_thread.refresh_from_db()
    assert instagram_thread.waiting_on == "CLINIC"
    assert lookups == ["INSTAGRAM"]
    assert adapter.outbox == []


def test_case12_disconnected_instagram_account_is_a_stable_failed_message_without_provider_attempt(
    staff_client, instagram_thread, monkeypatch
):
    account = instagram_thread.channel_identity.channel_account
    account.is_active = False
    account.save(update_fields=["is_active"])
    adapter = FakeInstagramMessaging(now=lambda: NOW)
    lookups = []
    monkeypatch.setattr(
        providers,
        "messaging",
        lambda provider=None: lookups.append(provider) or adapter,
    )

    response = send(staff_client, instagram_thread)

    assert response.status_code == 201
    assert (response.json()["state"], response.json()["error_code"]) == (
        "FAILED",
        "channel_account_inactive",
    )
    instagram_thread.refresh_from_db()
    assert instagram_thread.waiting_on == "CLINIC"
    assert lookups == []
    assert adapter.outbox == []


class UnavailableInstagramMessaging(FakeInstagramMessaging):
    def __init__(self):
        super().__init__(now=lambda: NOW)
        self.calls = 0
        self.unavailable = True

    def send_text(self, **kwargs):
        self.calls += 1
        if self.unavailable:
            raise ProviderUnavailable("fictional timeout")
        return super().send_text(**kwargs)


def test_case13_unavailable_instagram_send_is_unknown_and_same_key_never_resends(
    staff_client, instagram_thread, monkeypatch
):
    adapter = UnavailableInstagramMessaging()
    lookups = []
    monkeypatch.setattr(
        providers,
        "messaging",
        lambda provider=None: lookups.append(provider) or adapter,
    )
    key = uuid.uuid4()

    first_response = send(staff_client, instagram_thread, key=key)
    first = first_response.json()
    adapter.unavailable = False
    retry_response = send(staff_client, instagram_thread, key=key)

    assert first_response.status_code == retry_response.status_code == 201
    assert (first["state"], first["error_code"]) == ("UNKNOWN", "provider_unavailable")
    assert retry_response.json() == first
    assert (adapter.calls, lookups) == (1, ["INSTAGRAM"])
    assert adapter.outbox == []


def test_case7_messenger_qualifying_inbound_sends_one_mock_text_reply_and_reuses_its_request_key(
    staff_client, staff, messenger_thread, monkeypatch, frozen_now
):
    adapter = FakeMessengerMessaging(now=lambda: NOW)
    lookups = []
    monkeypatch.setattr(
        providers,
        "messaging",
        lambda provider=None: lookups.append(provider) or adapter,
    )
    key = uuid.UUID("00000000-0000-4000-8000-000000000021")

    first_response = send(staff_client, messenger_thread, key=key)
    second_response = send(staff_client, messenger_thread, key=key)

    assert first_response.status_code == second_response.status_code == 201
    first = first_response.json()
    assert (first["direction"], first["state"], first["error_code"]) == (
        "OUTBOUND",
        "SENT",
        None,
    )
    assert second_response.json() == first
    message = Message.objects.get(id=first["id"])
    assert (message.sent_by, message.provider_message_id) == (
        staff,
        adapter.sent[message.client_request_key].provider_message_id,
    )
    assert lookups == ["MESSENGER"]
    assert adapter.outbox == [
        {
            "to": "messenger-participant-fictional-send",
            "body": "Temos vaga amanhã às 10h.",
        }
    ]


@pytest.mark.parametrize(
    ("last_inbound_at", "profile", "error_code"),
    [
        (
            NOW - timedelta(hours=24, microseconds=1),
            MessengerAccessProfile(
                page_availability=MessengerPageAvailability.SELECTED,
                message_permission=MessengerMessagePermission.GRANTED,
            ),
            "messenger_reply_window_expired",
        ),
        (
            NOW - timedelta(hours=1),
            MessengerAccessProfile(
                page_availability=MessengerPageAvailability.SELECTED,
                message_permission=MessengerMessagePermission.MISSING,
            ),
            "messenger_message_permission_missing",
        ),
        (
            NOW - timedelta(hours=1),
            MessengerAccessProfile(
                page_availability=MessengerPageAvailability.MISSING,
                message_permission=MessengerMessagePermission.GRANTED,
            ),
            "messenger_page_required",
        ),
    ],
)
def test_case7_messenger_policy_or_disconnected_page_is_a_stable_failed_message_without_a_send(
    staff_client,
    messenger_thread,
    monkeypatch,
    frozen_now,
    last_inbound_at,
    profile,
    error_code,
):
    messenger_thread.last_inbound_at = last_inbound_at
    messenger_thread.save(update_fields=["last_inbound_at"])
    adapter = FakeMessengerMessaging(now=lambda: NOW, access_profile=profile)
    lookups = []
    monkeypatch.setattr(
        providers,
        "messaging",
        lambda provider=None: lookups.append(provider) or adapter,
    )

    response = send(staff_client, messenger_thread)

    assert response.status_code == 201
    assert (response.json()["state"], response.json()["error_code"]) == ("FAILED", error_code)
    messenger_thread.refresh_from_db()
    assert messenger_thread.waiting_on == "CLINIC"
    assert lookups == ["MESSENGER"]
    assert adapter.outbox == []


def test_case7_inactive_messenger_page_is_a_stable_failed_message_without_a_provider_attempt(
    staff_client, messenger_thread, monkeypatch, frozen_now
):
    account = messenger_thread.channel_identity.channel_account
    account.is_active = False
    account.save(update_fields=["is_active"])
    adapter = FakeMessengerMessaging(now=lambda: NOW)
    lookups = []
    monkeypatch.setattr(
        providers,
        "messaging",
        lambda provider=None: lookups.append(provider) or adapter,
    )

    response = send(staff_client, messenger_thread)

    assert response.status_code == 201
    assert (response.json()["state"], response.json()["error_code"]) == (
        "FAILED",
        "channel_account_inactive",
    )
    messenger_thread.refresh_from_db()
    assert messenger_thread.waiting_on == "CLINIC"
    assert lookups == []
    assert adapter.outbox == []


class UnavailableMessengerMessaging(FakeMessengerMessaging):
    def __init__(self):
        super().__init__(now=lambda: NOW)
        self.calls = 0
        self.unavailable = True

    def send_text(self, **kwargs):
        self.calls += 1
        if self.unavailable:
            raise ProviderUnavailable("fictional timeout")
        return super().send_text(**kwargs)


def test_case7_messenger_timeout_is_an_unknown_message_and_same_key_never_resends(
    staff_client, messenger_thread, monkeypatch, frozen_now
):
    adapter = UnavailableMessengerMessaging()
    lookups = []
    monkeypatch.setattr(
        providers,
        "messaging",
        lambda provider=None: lookups.append(provider) or adapter,
    )
    key = uuid.UUID("00000000-0000-4000-8000-000000000022")

    first_response = send(staff_client, messenger_thread, key=key)
    first = first_response.json()
    adapter.unavailable = False
    retry_response = send(staff_client, messenger_thread, key=key)

    assert first_response.status_code == retry_response.status_code == 201
    assert (first["state"], first["error_code"]) == ("UNKNOWN", "provider_unavailable")
    assert retry_response.json() == first
    assert (adapter.calls, lookups) == (1, ["MESSENGER"])
    assert adapter.outbox == []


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
    monkeypatch.setattr(
        providers, "messaging", lambda provider=None: Failing(ProviderRejected("nope"))
    )

    body = send(staff_client, thread).json()

    assert (body["state"], body["error_code"]) == ("FAILED", "provider_rejected")
    thread.refresh_from_db()
    assert thread.waiting_on == "CLINIC"


def test_an_ambiguous_send_is_unknown_and_never_retried_with_the_same_key(
    staff_client, thread, monkeypatch
):
    provider = Failing(ProviderUnavailable("timeout"))
    monkeypatch.setattr(providers, "messaging", lambda _provider=None: provider)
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
    monkeypatch.setattr(providers, "messaging", lambda _provider=None: provider)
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


def test_reconciliation_marks_only_stale_interrupted_dispatches_as_unknown(
    thread, fake, monkeypatch, staff
):
    stale = Message.objects.create(
        conversation=thread,
        channel_account=thread.channel_identity.channel_account,
        direction="OUTBOUND",
        body="Mensagem fictícia interrompida.",
        state="PENDING",
        error_code="dispatch_in_progress",
        client_request_key=uuid.uuid4(),
        sent_by=staff,
    )
    recent = Message.objects.create(
        conversation=thread,
        channel_account=thread.channel_identity.channel_account,
        direction="OUTBOUND",
        body="Mensagem fictícia em curso.",
        state="PENDING",
        error_code="dispatch_in_progress",
        client_request_key=uuid.uuid4(),
    )
    ordinary_pending = Message.objects.create(
        conversation=thread,
        channel_account=thread.channel_identity.channel_account,
        direction="OUTBOUND",
        body="Mensagem fictícia pendente.",
        state="PENDING",
        client_request_key=uuid.uuid4(),
    )
    old_provider_failure = Message.objects.create(
        conversation=thread,
        channel_account=thread.channel_identity.channel_account,
        direction="OUTBOUND",
        body="Mensagem fictícia com falha.",
        state="PENDING",
        error_code="provider_unavailable",
        client_request_key=uuid.uuid4(),
    )
    Message.objects.filter(id=stale.id).update(updated_at=NOW - timedelta(minutes=5))
    Message.objects.filter(id=recent.id).update(updated_at=NOW - timedelta(minutes=4, seconds=59))
    Message.objects.filter(id__in=[ordinary_pending.id, old_provider_failure.id]).update(
        updated_at=NOW - timedelta(days=1)
    )

    def provider_must_not_be_used(*_args, **_kwargs):
        pytest.fail("Reconciliation must not contact a provider.")

    monkeypatch.setattr(providers, "messaging", provider_must_not_be_used)

    assert reconcile_interrupted_dispatches(now=NOW) == 1
    assert reconcile_interrupted_dispatches(now=NOW) == 0

    stale.refresh_from_db()
    recent.refresh_from_db()
    ordinary_pending.refresh_from_db()
    old_provider_failure.refresh_from_db()
    assert (stale.state, stale.error_code) == ("UNKNOWN", "dispatch_outcome_unknown")
    assert (recent.state, recent.error_code) == ("PENDING", "dispatch_in_progress")
    assert (ordinary_pending.state, ordinary_pending.error_code) == ("PENDING", None)
    assert (old_provider_failure.state, old_provider_failure.error_code) == (
        "PENDING",
        "provider_unavailable",
    )
    assert fake.outbox == []

    repeated = send_message(
        conversation=thread,
        body=stale.body,
        client_request_key=stale.client_request_key,
        actor=staff,
    )
    assert (repeated.id, repeated.state, repeated.error_code) == (
        stale.id,
        "UNKNOWN",
        "dispatch_outcome_unknown",
    )


def test_reconciliation_does_not_change_final_or_already_unknown_results(thread):
    messages = [
        Message.objects.create(
            conversation=thread,
            channel_account=thread.channel_identity.channel_account,
            direction="OUTBOUND",
            body="Resultado fictício.",
            state=state,
            error_code="dispatch_in_progress" if state == "PENDING" else "provider_unavailable",
            client_request_key=uuid.uuid4(),
        )
        for state in ("SENT", "FAILED", "UNKNOWN")
    ]
    Message.objects.filter(id__in=[message.id for message in messages]).update(
        updated_at=NOW - timedelta(days=1)
    )

    assert reconcile_interrupted_dispatches(now=NOW) == 0

    assert list(
        Message.objects.filter(id__in=[message.id for message in messages]).values_list(
            "state", "error_code"
        )
    ) == [
        ("SENT", "provider_unavailable"),
        ("FAILED", "provider_unavailable"),
        ("UNKNOWN", "provider_unavailable"),
    ]


def test_dispatch_grace_starts_when_the_request_is_claimed(thread):
    message = Message.objects.create(
        conversation=thread,
        channel_account=thread.channel_identity.channel_account,
        direction="OUTBOUND",
        body="Mensagem fictícia com início antigo.",
        state="PENDING",
        client_request_key=uuid.uuid4(),
    )
    Message.objects.filter(id=message.id).update(updated_at=NOW - timedelta(days=1))

    with time_machine.travel(NOW, tick=False):
        assert _claim_delivery(message=message)

    assert reconcile_interrupted_dispatches(now=NOW + timedelta(minutes=4, seconds=59)) == 0
    assert reconcile_interrupted_dispatches(now=NOW + timedelta(minutes=5)) == 1

    message.refresh_from_db()
    assert (message.state, message.error_code) == ("UNKNOWN", "dispatch_outcome_unknown")


def test_claim_schedules_one_durable_recovery_after_the_grace_period(thread, monkeypatch):
    from apps.messaging import tasks

    scheduled = []

    class RecoveryTask:
        def using(self, *, run_after):
            scheduled.append(run_after)
            return self

        def enqueue(self):
            return None

    monkeypatch.setattr(tasks, "reconcile_interrupted_dispatches", RecoveryTask())
    message = Message.objects.create(
        conversation=thread,
        channel_account=thread.channel_identity.channel_account,
        direction="OUTBOUND",
        body="Mensagem fictícia para recuperação.",
        state="PENDING",
        client_request_key=uuid.uuid4(),
    )

    with time_machine.travel(NOW, tick=False):
        assert _claim_delivery(message=message)

    assert scheduled == [NOW + timedelta(minutes=5)]


def test_confirmed_provider_success_supersedes_recovery_during_a_slow_send(
    staff_client, thread, monkeypatch
):
    key = uuid.uuid4()

    class SlowProvider(FakeMessaging):
        def send_text(self, **kwargs):
            message = Message.objects.get(client_request_key=key)
            Message.objects.filter(id=message.id).update(updated_at=NOW - timedelta(minutes=5))
            assert reconcile_interrupted_dispatches(now=NOW) == 1
            return super().send_text(**kwargs)

    provider = SlowProvider(now=lambda: NOW)
    monkeypatch.setattr(providers, "messaging", lambda _provider=None: provider)

    response = send(staff_client, thread, key=key)

    assert response.status_code == 201
    message = Message.objects.get(id=response.json()["id"])
    assert (message.state, message.error_code, message.provider_message_id) == (
        "SENT",
        None,
        provider.sent[key].provider_message_id,
    )
    thread.refresh_from_db()
    assert thread.waiting_on == "CONTACT"


def test_a_reply_that_arrives_during_the_send_keeps_the_clinic_waiting(
    staff_client, thread, monkeypatch
):
    class Replying(FakeMessaging):
        def send_text(self, **kwargs):
            Conversation.objects.filter(id=thread.id).update(
                last_inbound_at=NOW + timedelta(seconds=1)
            )
            return super().send_text(**kwargs)

    monkeypatch.setattr(providers, "messaging", lambda provider=None: Replying(now=lambda: NOW))

    assert send(staff_client, thread).json()["state"] == "SENT"
    thread.refresh_from_db()
    assert thread.waiting_on == "CLINIC"


def test_a_key_created_concurrently_is_reused(staff_client, staff, thread, fake, monkeypatch):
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
                sent_by=staff,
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
