"""Durable system preparation must preserve staff authority and current booking data."""

import hashlib
import hmac
import json
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

import pytest
from django.db import close_old_connections, connection
from django.utils import timezone
from django_tasks_db.models import DBTaskResult
from rest_framework.exceptions import PermissionDenied

from apps.accounts.models import User
from apps.contacts.models import ANONYMIZED_NAME, ConsentRecord, Contact
from apps.core.errors import ConflictError, DomainError
from apps.integrations import providers
from apps.integrations.errors import ProviderRejected, ProviderUnavailable
from apps.integrations.meta import FakeMessaging
from apps.messaging import services
from apps.messaging.models import (
    ChannelAccount,
    ChannelIdentity,
    Conversation,
    Message,
    WebhookDelivery,
)
from apps.scheduling.models import Appointment, Calendar, NotificationJob

pytestmark = pytest.mark.django_db


@pytest.fixture
def prepared_source(staff, contact, settings, monkeypatch):
    now = timezone.now()
    owner = User.objects.create_user(username="fictional-inbox-owner")
    account = ChannelAccount.objects.create(
        provider="WHATSAPP", external_account_id="fictional-confirmation-account"
    )
    identity = ChannelIdentity.objects.create(
        channel_account=account,
        external_identity_id="fictional-recipient",
        contact=contact,
        link_state="LINKED",
    )
    conversation = Conversation.objects.create(channel_identity=identity, assigned_to=owner)
    calendar = Calendar.objects.create(
        google_calendar_id="fictional-confirmation-calendar", label="Agenda fictícia"
    )
    appointment = Appointment.objects.create(
        calendar=calendar,
        contact=contact,
        created_by=staff,
        starts_at=now + timedelta(days=1),
        ends_at=now + timedelta(days=1, minutes=30),
        sync_state="SYNCED",
        google_event_id="fictional-booking-event",
        client_request_key=uuid.uuid4(),
    )
    job = NotificationJob.objects.create(
        appointment=appointment,
        appointment_version=appointment.version,
        kind="CONFIRMATION",
        due_at=now,
        requested_by=staff,
    )
    settings.MESSAGING_MOCK_WHATSAPP_TEMPLATES = {
        account.external_account_id: {
            "fictional_booking": {
                "language": "pt_PT",
                "parameter_count": 2,
                "simulated_approval": True,
            }
        }
    }
    monkeypatch.setattr(
        providers, "messaging", lambda *a, **k: pytest.fail("Preparation must not call a provider")
    )
    return job, identity, conversation, appointment, account


def prepare(source, **changes):
    job, identity, *_ = source
    return services.prepare_notification_message(
        job_id=job.id,
        identity_id=identity.id,
        template_name="fictional_booking",
        language="pt_PT",
        **changes,
    )


def test_system_preparation_is_durable_idempotent_and_does_not_take_staff_ownership(
    prepared_source,
):
    job, identity, conversation, appointment, _ = prepared_source
    original_owner = conversation.assigned_to_id
    message = prepare(prepared_source)
    replay = prepare(prepared_source)
    job.refresh_from_db()
    conversation.refresh_from_db()
    message.refresh_from_db()
    assert replay.id == message.id and Message.objects.count() == 1
    assert (
        message.state,
        message.kind,
        message.sent_by_id,
        message.appointment_id,
        message.client_request_key,
    ) == ("PENDING", "TEMPLATE", None, appointment.id, job.id)
    assert message.template_payload == {"language": "pt_PT", "parameters": ["25/09/2026", "10:00"]}
    assert message.body == "Confirmação da marcação: 25/09/2026 às 10:00."
    assert (job.state, job.message_id, job.channel_identity_id, job.attempts) == (
        "SCHEDULED",
        message.id,
        identity.id,
        0,
    )
    assert (conversation.assigned_to_id, conversation.assignment_version) == (original_owner, 1)


@pytest.mark.parametrize(
    "change",
    [
        "cancelled",
        "unsynced",
        "pending_change",
        "stale_version",
        "past",
        "inactive_calendar",
        "inactive_account",
        "wrong_provider",
        "unlinked",
        "unavailable_contact",
        "archived",
        "opted_out",
        "missing_catalog",
        "future_job",
        "wrong_kind",
        "unknown_job",
    ],
)
def test_ineligible_system_preparation_has_no_message_or_job_binding(
    prepared_source, settings, change
):
    job, identity, conversation, appointment, account = prepared_source
    if change == "cancelled":
        appointment.state = "CANCELLED"
    elif change == "unsynced":
        appointment.sync_state = "PENDING"
    elif change == "pending_change":
        appointment.pending_change = {"action": "CANCEL"}
    elif change == "stale_version":
        job.appointment_version += 1
    elif change == "past":
        appointment.starts_at -= timedelta(days=2)
        appointment.ends_at -= timedelta(days=2)
    elif change == "inactive_calendar":
        appointment.calendar.is_active = False
        appointment.calendar.save()
    elif change == "inactive_account":
        account.is_active = False
        account.save()
    elif change == "wrong_provider":
        account.provider = "INSTAGRAM"
        account.save()
    elif change == "unlinked":
        identity.link_state = "UNLINKED"
        identity.contact = None
        identity.save()
    elif change == "unavailable_contact":
        appointment.contact.anonymized_at = timezone.now()
        appointment.contact.display_name = ANONYMIZED_NAME
        appointment.contact.phone = None
        appointment.contact.email = None
        appointment.contact.citizen_card = None
        appointment.contact.address = None
        appointment.contact.save()
    elif change == "archived":
        conversation.state = "ARCHIVED"
        conversation.save()
    elif change == "opted_out":
        ConsentRecord.objects.create(
            contact=appointment.contact,
            purpose="MESSAGING",
            decision="WITHDRAWN",
            policy_version="fictional-v1",
            source="STAFF",
        )
    elif change == "missing_catalog":
        settings.MESSAGING_MOCK_WHATSAPP_TEMPLATES = {}
    elif change == "future_job":
        job.due_at += timedelta(minutes=1)
    elif change == "wrong_kind":
        job.kind = "REMINDER_48H"
    elif change == "unknown_job":
        job.state = "UNKNOWN"
    appointment.save()
    job.save()
    with pytest.raises(DomainError):
        prepare(prepared_source)
    job.refresh_from_db()
    assert not Message.objects.exists()
    assert job.message_id is None and job.channel_identity_id is None


def test_system_preparation_refuses_mismatched_contact(prepared_source):
    job, identity, *_ = prepared_source
    identity.contact = Contact.objects.create(
        display_name="Outro contacto fictício", source="MANUAL"
    )
    identity.save()
    with pytest.raises(DomainError):
        prepare(prepared_source)
    assert not Message.objects.exists()
    job.refresh_from_db()
    assert job.message_id is None


def test_unrelated_request_key_collision_never_adopts_an_existing_staff_message(
    prepared_source, staff
):
    job, _, conversation, *_ = prepared_source
    original = Message.objects.create(
        conversation=conversation,
        channel_account=conversation.channel_identity.channel_account,
        direction="OUTBOUND",
        body="Outro envio fictício.",
        state="SENT",
        sent_by=staff,
        client_request_key=job.id,
    )
    with pytest.raises(ConflictError):
        prepare(prepared_source)
    job.refresh_from_db()
    original.refresh_from_db()
    assert job.message_id is None and original.body == "Outro envio fictício."
    assert Message.objects.count() == 1


def test_changed_template_input_cannot_replace_a_prepared_attempt(prepared_source, settings):
    job, identity, *_ = prepared_source
    original = prepare(prepared_source)
    settings.MESSAGING_MOCK_WHATSAPP_TEMPLATES[identity.channel_account.external_account_id][
        "fictional_other"
    ] = {"language": "pt_PT", "parameter_count": 2, "simulated_approval": True}
    with pytest.raises(ConflictError):
        services.prepare_notification_message(
            job_id=job.id,
            identity_id=identity.id,
            template_name="fictional_other",
            language="pt_PT",
        )
    original.refresh_from_db()
    assert original.template_name == "fictional_booking"
    assert Message.objects.count() == 1


def test_staff_cannot_replay_or_claim_system_authorship(prepared_source, staff):
    message = prepare(prepared_source)
    _, _, conversation, *_ = prepared_source
    # Staff template bodies differ from the system confirmation; either payload conflict
    # or original-author refusal must stop the public staff path before provider access.
    with pytest.raises((ConflictError, PermissionDenied)):
        services.send_template(
            conversation=conversation,
            template_name=message.template_name,
            language=message.template_payload["language"],
            parameters=message.template_payload["parameters"],
            client_request_key=message.client_request_key,
            actor=staff,
        )
    assert Message.objects.count() == 1


@pytest.mark.django_db(transaction=True)
def test_five_workers_prepare_one_system_message_without_changing_owner(prepared_source):
    job, identity, conversation, *_ = prepared_source
    original_owner = conversation.assigned_to_id
    barrier = Barrier(5)

    def worker():
        close_old_connections()
        try:
            barrier.wait(timeout=10)
            return services.prepare_notification_message(
                job_id=job.id,
                identity_id=identity.id,
                template_name="fictional_booking",
                language="pt_PT",
            ).id
        finally:
            connection.close()

    with ThreadPoolExecutor(max_workers=5) as pool:
        results = [future.result(timeout=15) for future in [pool.submit(worker) for _ in range(5)]]

    assert len(set(results)) == 1 and Message.objects.count() == 1
    job.refresh_from_db()
    conversation.refresh_from_db()
    assert job.message_id == results[0] and job.channel_identity_id == identity.id
    assert job.state == "SCHEDULED" and job.attempts == 0
    assert conversation.assigned_to_id == original_owner and conversation.assignment_version == 1


@pytest.fixture
def dispatch_source(prepared_source, settings, monkeypatch):
    job, identity, *_ = prepared_source
    settings.MESSAGING_MOCK_WHATSAPP_TEMPLATES[identity.channel_account.external_account_id][
        "fictional_booking"
    ]["notification_kind"] = "CONFIRMATION"
    adapter = FakeMessaging()
    monkeypatch.setattr(providers, "messaging", lambda provider=None: adapter)
    return prepared_source, adapter


def test_dispatch_binds_and_sends_one_system_confirmation_through_scheduling_delegate(
    dispatch_source,
):
    from apps.scheduling.services import dispatch_notification

    source, adapter = dispatch_source
    job, _, conversation, appointment, _ = source
    original_owner = conversation.assigned_to_id
    sent = dispatch_notification(job=job)
    again = dispatch_notification(job=job)
    message = Message.objects.get(id=sent.message_id)
    conversation.refresh_from_db()
    assert (sent.state, again.state, sent.attempts) == ("SENT", "SENT", 1)
    assert message.state == "SENT" and message.sent_by_id is None
    assert message.appointment_id == appointment.id and message.client_request_key == job.id
    assert len(adapter.outbox) == Message.objects.count() == 1
    assert conversation.assigned_to_id == original_owner and conversation.assignment_version == 1


@pytest.mark.parametrize(
    "error,expected", [(ProviderRejected(), "FAILED"), (ProviderUnavailable(), "UNKNOWN")]
)
def test_dispatch_failure_is_durable_and_ambiguous_retry_does_not_send(
    dispatch_source, monkeypatch, error, expected
):
    source, adapter = dispatch_source
    job, *_ = source
    calls = []

    def fail(**kwargs):
        calls.append(kwargs["request_key"])
        raise error

    monkeypatch.setattr(adapter, "send_template", fail)
    first = services.dispatch_notification(job=job)
    second = services.dispatch_notification(job=job)
    assert (first.state, second.state) == (expected, expected)
    assert calls == [job.id] and Message.objects.count() == 1
    assert Message.objects.get().state == expected


@pytest.mark.parametrize(
    "condition,expected,error_code",
    [
        ("stale", "SUPERSEDED", "notification_obsolete"),
        ("cancelled", "SUPERSEDED", "notification_obsolete"),
        ("pending", "SCHEDULED", None),
        ("missing_identity", "FAILED", "notification_identity_missing"),
        ("ambiguous_identity", "FAILED", "notification_identity_ambiguous"),
        ("missing_template", "FAILED", "template_not_available"),
        ("opted_out", "CANCELLED", "opted_out"),
    ],
)
def test_dispatch_refuses_unavailable_or_stale_work(
    dispatch_source, settings, condition, expected, error_code
):
    source, adapter = dispatch_source
    job, identity, _, appointment, account = source
    if condition == "stale":
        job.appointment_version += 1
        job.save()
    elif condition == "cancelled":
        appointment.state = "CANCELLED"
        appointment.save()
    elif condition == "pending":
        appointment.pending_change = {"action": "CANCEL"}
        appointment.save()
    elif condition == "missing_identity":
        identity.link_state = "UNLINKED"
        identity.contact = None
        identity.save()
    elif condition == "ambiguous_identity":
        ChannelIdentity.objects.create(
            channel_account=account,
            external_identity_id="fictional-second-destination",
            contact=appointment.contact,
            link_state="LINKED",
        )
    elif condition == "missing_template":
        settings.MESSAGING_MOCK_WHATSAPP_TEMPLATES = {}
    elif condition == "opted_out":
        ConsentRecord.objects.create(
            contact=appointment.contact,
            purpose="MESSAGING",
            decision="WITHDRAWN",
            policy_version="fictional-v1",
            source="STAFF",
        )
    result = services.dispatch_notification(job=job)
    assert (result.state, result.error_code) == (expected, error_code)
    assert not Message.objects.exists() and adapter.outbox == []


def test_pre_dispatch_failure_retries_same_key_only_when_due_without_taking_owner(
    dispatch_source, monkeypatch, time_machine
):
    source, adapter = dispatch_source
    job, _, conversation, *_ = source
    original_owner = conversation.assigned_to_id
    now = timezone.now()
    real = adapter.send_template
    calls = []

    def transient(**kwargs):
        calls.append(kwargs["request_key"])
        if len(calls) == 1:
            raise ProviderUnavailable(dispatched=False)
        return real(**kwargs)

    monkeypatch.setattr(adapter, "send_template", transient)
    first = services.dispatch_notification(job=job)
    assert (first.state, first.error_code, first.attempts) == (
        "SCHEDULED",
        "provider_unreachable",
        1,
    )
    message_id = first.message_id
    services.dispatch_notification(job=job)
    assert calls == [job.id]
    time_machine.move_to(now + timedelta(minutes=1), tick=False)
    sent = services.dispatch_notification(job=job)
    assert sent.state == "SENT" and sent.message_id == message_id and sent.attempts == 2
    assert calls == [job.id, job.id] and len(adapter.outbox) == Message.objects.count() == 1
    conversation.refresh_from_db()
    assert conversation.assigned_to_id == original_owner


def test_interrupted_notification_becomes_unknown_without_another_provider_call(
    dispatch_source, monkeypatch
):
    source, adapter = dispatch_source
    job, *_ = source
    now = timezone.now()

    def stopped(**kwargs):
        raise RuntimeError("fictional stopped process")

    monkeypatch.setattr(services, "_deliver", stopped)
    with pytest.raises(RuntimeError):
        services.dispatch_notification(job=job)
    job.refresh_from_db()
    assert job.state == "SENDING" and job.attempts == 1
    result = services.reconcile_notification_outcome(job_id=job.id, now=now + timedelta(minutes=6))
    assert result.state == "UNKNOWN" and Message.objects.get().state == "UNKNOWN"
    assert services.dispatch_notification(job=job).state == "UNKNOWN" and adapter.outbox == []


@pytest.mark.django_db(transaction=True)
def test_five_workers_dispatch_one_confirmation(dispatch_source, monkeypatch):
    source, adapter = dispatch_source
    job, *_ = source
    barrier = Barrier(5)
    calls = []
    real = adapter.send_template

    def send(**kwargs):
        calls.append(kwargs["request_key"])
        return real(**kwargs)

    monkeypatch.setattr(adapter, "send_template", send)

    def worker():
        close_old_connections()
        try:
            barrier.wait(timeout=10)
            return services.dispatch_notification(job=job).state
        finally:
            connection.close()

    with ThreadPoolExecutor(max_workers=5) as pool:
        results = [future.result(timeout=15) for future in [pool.submit(worker) for _ in range(5)]]
    assert set(results) <= {"SENDING", "SENT"}
    job.refresh_from_db()
    assert job.state == "SENT" and job.attempts == 1
    assert calls == [job.id] and len(adapter.outbox) == Message.objects.count() == 1


def test_known_pre_dispatch_failure_stops_after_three_attempts(
    dispatch_source, monkeypatch, time_machine
):
    source, adapter = dispatch_source
    job, *_ = source
    now = timezone.now()
    calls = []

    def offline(**kwargs):
        calls.append(kwargs["request_key"])
        raise ProviderUnavailable(dispatched=False)

    monkeypatch.setattr(adapter, "send_template", offline)
    for minute in range(3):
        time_machine.move_to(now + timedelta(minutes=minute), tick=False)
        result = services.dispatch_notification(job=job)
    assert result.state == "FAILED" and result.attempts == 3
    assert calls == [job.id] * 3 and Message.objects.count() == 1
    assert Message.objects.get().state == "FAILED"
    time_machine.move_to(now + timedelta(minutes=4), tick=False)
    assert services.dispatch_notification(job=job).state == "FAILED"
    assert len(calls) == 3


def signed_notification_status(source, settings, mid, status, *, correlate=False):
    job, _, _, _, account = source
    settings.META_APP_SECRET = "fictional-notification-secret"
    item = {"id": mid, "status": status, "timestamp": str(int(timezone.now().timestamp()))}
    if correlate:
        item["biz_opaque_callback_data"] = str(job.id)
    if status == "failed":
        item["errors"] = [{"code": 131000}]
    body = json.dumps(
        {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "changes": [
                        {
                            "field": "messages",
                            "value": {
                                "metadata": {"phone_number_id": account.external_account_id},
                                "statuses": [item],
                            },
                        }
                    ]
                }
            ],
        }
    ).encode()
    signature = (
        "sha256=" + hmac.new(settings.META_APP_SECRET.encode(), body, hashlib.sha256).hexdigest()
    )
    delivery = services.store_webhook(
        provider=WebhookDelivery.Source.META_WHATSAPP, body=body, signature=signature
    )
    assert services.process_webhook(delivery=delivery).state == "PROCESSED"


def test_signed_late_callback_reconciles_unknown_notification_without_reposting(
    dispatch_source, monkeypatch, settings
):
    source, adapter = dispatch_source
    job, *_ = source
    calls = []

    def timeout(**kwargs):
        calls.append(kwargs["request_key"])
        raise ProviderUnavailable()

    monkeypatch.setattr(adapter, "send_template", timeout)
    assert services.dispatch_notification(job=job).state == "UNKNOWN"
    queued_before = DBTaskResult.objects.filter(
        task_path="apps.messaging.tasks.reconcile_notification_outcome"
    ).count()
    signed_notification_status(
        source, settings, "fictional-late-confirmation", "delivered", correlate=True
    )
    assert Message.objects.get().state == "DELIVERED"
    assert (
        DBTaskResult.objects.filter(
            task_path="apps.messaging.tasks.reconcile_notification_outcome"
        ).count()
        == queued_before + 1
    )
    result = services.reconcile_notification_outcome(job_id=job.id, now=timezone.now())
    assert result.state == "SENT" and result.error_code is None
    assert services.dispatch_notification(job=job).state == "SENT" and calls == [job.id]


def test_signed_failed_delivery_updates_notification_outcome(dispatch_source, settings):
    source, adapter = dispatch_source
    job, *_ = source
    sent = services.dispatch_notification(job=job)
    message = Message.objects.get(id=sent.message_id)
    signed_notification_status(source, settings, message.provider_message_id, "failed")
    result = services.reconcile_notification_outcome(job_id=job.id, now=timezone.now())
    assert (result.state, result.error_code) == ("FAILED", "131000")
    assert len(adapter.outbox) == 1 and Message.objects.count() == 1


@pytest.mark.django_db(transaction=True)
def test_early_correlated_callback_is_preserved_and_provider_io_is_outside_transaction(
    dispatch_source, monkeypatch, settings
):
    source, adapter = dispatch_source
    job, *_ = source
    real = adapter.send_template

    def early(**kwargs):
        assert not connection.in_atomic_block
        sent = real(**kwargs)
        signed_notification_status(
            source, settings, sent.provider_message_id, "delivered", correlate=True
        )
        return sent

    monkeypatch.setattr(adapter, "send_template", early)
    result = services.dispatch_notification(job=job)
    assert result.state == "SENT" and Message.objects.get().state == "DELIVERED"
    assert len(adapter.outbox) == Message.objects.count() == 1


@pytest.mark.parametrize("message_state", ["PENDING", "SENT", "UNKNOWN"])
def test_invalid_job_binding_does_not_fail_an_unrelated_staff_attempt(
    dispatch_source, staff, message_state
):
    source, adapter = dispatch_source
    job, _, conversation, *_ = source
    unrelated = Message.objects.create(
        conversation=conversation,
        channel_account=conversation.channel_identity.channel_account,
        direction="OUTBOUND",
        body="Envio de funcionário fictício.",
        state=message_state,
        sent_by=staff,
        client_request_key=uuid.uuid4(),
    )
    job.message = unrelated
    job.save()
    result = services.dispatch_notification(job=job)
    unrelated.refresh_from_db()
    assert result.state == "FAILED" and adapter.outbox == []
    assert unrelated.state == message_state and unrelated.error_code is None


@pytest.mark.parametrize("catalog_change", ["undesignated", "ambiguous", "replacement"])
@pytest.mark.parametrize("retry", [False, True])
def test_bound_attempt_requires_current_unique_confirmation_template(
    dispatch_source, settings, monkeypatch, time_machine, catalog_change, retry
):
    source, adapter = dispatch_source
    job, identity, *_ = source
    calls = []

    def offline(**kwargs):
        calls.append(kwargs["request_key"])
        raise ProviderUnavailable(dispatched=False)

    monkeypatch.setattr(adapter, "send_template", offline)
    now = timezone.now()
    if retry:
        assert services.dispatch_notification(job=job).state == "SCHEDULED"
        time_machine.move_to(now + timedelta(minutes=1), tick=False)
    else:
        prepare(source)
    catalog = settings.MESSAGING_MOCK_WHATSAPP_TEMPLATES[
        identity.channel_account.external_account_id
    ]
    if catalog_change in {"undesignated", "replacement"}:
        catalog["fictional_booking"].pop("notification_kind")
    if catalog_change in {"ambiguous", "replacement"}:
        catalog["fictional_other_confirmation"] = {
            "language": "pt_PT",
            "parameter_count": 2,
            "simulated_approval": True,
            "notification_kind": "CONFIRMATION",
        }
    result = services.dispatch_notification(job=job)
    assert result.state == "FAILED" and Message.objects.count() == 1
    assert calls == ([job.id] if retry else [])
    assert Message.objects.get().template_name == "fictional_booking"


@pytest.mark.parametrize("change", ["reschedule", "reschedule_with_job", "cancel"])
def test_pre_dispatch_result_does_not_reschedule_obsolete_job(dispatch_source, monkeypatch, change):
    source, adapter = dispatch_source
    job, _, _, appointment, *_ = source
    newer_id = None

    def changed_before_result(**kwargs):
        nonlocal newer_id
        appointment.version += 1
        if change == "cancel":
            appointment.state = "CANCELLED"
        else:
            appointment.starts_at += timedelta(hours=1)
            appointment.ends_at += timedelta(hours=1)
        appointment.save()
        if change == "reschedule_with_job":
            newer = NotificationJob.objects.create(
                appointment=appointment,
                appointment_version=appointment.version,
                kind="CONFIRMATION",
                due_at=timezone.now(),
            )
            newer_id = newer.id
        raise ProviderUnavailable(dispatched=False)

    monkeypatch.setattr(adapter, "send_template", changed_before_result)
    result = services.dispatch_notification(job=job)
    assert result.state == "SUPERSEDED" and result.error_code == "notification_obsolete"
    assert result.attempts == 1 and adapter.outbox == []
    assert services.dispatch_notification(job=job).state == "SUPERSEDED"
    if newer_id:
        newer = NotificationJob.objects.get(id=newer_id)
        assert newer.state == "SCHEDULED" and newer.attempts == 0 and newer.message_id is None


def test_ambiguous_result_after_reschedule_keeps_honest_unknown_outcome(
    dispatch_source, monkeypatch
):
    source, adapter = dispatch_source
    job, _, _, appointment, *_ = source

    def changed_after_possible_dispatch(**kwargs):
        appointment.version += 1
        appointment.save()
        raise ProviderUnavailable()

    monkeypatch.setattr(adapter, "send_template", changed_after_possible_dispatch)
    result = services.dispatch_notification(job=job)
    assert result.state == "UNKNOWN" and Message.objects.get().state == "UNKNOWN"
    assert result.attempts == 1 and adapter.outbox == []


def configure_reminder(dispatch_source, settings):
    source, adapter = dispatch_source
    job, identity, *_ = source
    job.kind = "REMINDER_24H"
    job.save(update_fields=["kind"])
    settings.MESSAGING_MOCK_WHATSAPP_TEMPLATES[identity.channel_account.external_account_id][
        "fictional_reminder"
    ] = {
        "language": "pt_PT",
        "parameter_count": 2,
        "simulated_approval": True,
        "notification_kind": "REMINDER_24H",
    }
    return source, adapter


def test_reminder_dispatch_is_durable_and_uses_its_own_template(dispatch_source, settings):
    source, adapter = configure_reminder(dispatch_source, settings)
    job, *_ = source
    result = services.dispatch_notification(job=job)
    replay = services.dispatch_notification(job=job)
    message = Message.objects.get(id=result.message_id)
    assert (result.state, replay.state, result.attempts) == ("SENT", "SENT", 1)
    assert message.template_name == "fictional_reminder"
    assert message.body.startswith("Lembrete da marcação:")
    assert len(adapter.outbox) == 1


def test_reminder_specific_opt_out_blocks_only_reminder(dispatch_source, settings):
    source, adapter = configure_reminder(dispatch_source, settings)
    job, _, _, appointment, _ = source
    ConsentRecord.objects.create(
        contact=appointment.contact,
        purpose="REMINDERS",
        decision="WITHDRAWN",
        policy_version="fictional-v1",
        source="STAFF",
    )
    result = services.dispatch_notification(job=job)
    assert (result.state, result.error_code) == ("CANCELLED", "opted_out")
    assert not Message.objects.exists() and not adapter.outbox


@pytest.mark.parametrize("condition", ["cancelled", "stale", "future", "missing_template"])
def test_reminder_checks_current_booking_and_template(dispatch_source, settings, condition):
    source, adapter = configure_reminder(dispatch_source, settings)
    job, identity, _, appointment, _ = source
    if condition == "cancelled":
        appointment.state = "CANCELLED"
        appointment.save()
    elif condition == "stale":
        job.appointment_version += 1
        job.save()
    elif condition == "future":
        job.due_at = timezone.now() + timedelta(hours=1)
        job.save()
    else:
        del settings.MESSAGING_MOCK_WHATSAPP_TEMPLATES[
            identity.channel_account.external_account_id
        ]["fictional_reminder"]
    result = services.dispatch_notification(job=job)
    assert (
        result.state
        == {
            "cancelled": "SUPERSEDED",
            "stale": "SUPERSEDED",
            "future": "SCHEDULED",
            "missing_template": "FAILED",
        }[condition]
    )
    assert not Message.objects.exists() and not adapter.outbox


@pytest.mark.parametrize(
    "error,expected", [(ProviderRejected(), "FAILED"), (ProviderUnavailable(), "UNKNOWN")]
)
def test_reminder_failure_and_ambiguous_result_never_blindly_resend(
    dispatch_source, settings, monkeypatch, error, expected
):
    source, adapter = configure_reminder(dispatch_source, settings)
    job, *_ = source
    calls = []

    def fail(**kwargs):
        calls.append(kwargs["request_key"])
        raise error

    monkeypatch.setattr(adapter, "send_template", fail)
    assert services.dispatch_notification(job=job).state == expected
    assert services.dispatch_notification(job=job).state == expected
    assert calls == [job.id] and Message.objects.count() == 1


@pytest.mark.django_db(transaction=True)
def test_five_workers_send_only_one_reminder(dispatch_source, settings):
    source, adapter = configure_reminder(dispatch_source, settings)
    job, *_ = source
    barrier = Barrier(5)

    def worker():
        close_old_connections()
        try:
            barrier.wait(timeout=10)
            services.dispatch_notification(job=job)
        finally:
            connection.close()

    with ThreadPoolExecutor(max_workers=5) as pool:
        futures = [pool.submit(worker) for _ in range(5)]
        for future in futures:
            future.result(timeout=30)
    job.refresh_from_db()
    assert job.state == "SENT" and job.attempts == 1
    assert Message.objects.count() == 1 and len(adapter.outbox) == 1


def test_reminder_live_mode_never_calls_provider(dispatch_source, settings):
    source, adapter = configure_reminder(dispatch_source, settings)
    job, *_ = source
    settings.INTEGRATIONS = "live"
    result = services.dispatch_notification(job=job)
    assert result.state == "FAILED" and result.error_code == "template_not_available"
    assert not Message.objects.exists() and not adapter.outbox


@pytest.mark.parametrize("kind", ["CONFIRMATION", "REMINDER_24H"])
def test_live_notification_requires_its_configured_account_template(
    dispatch_source, settings, kind
):
    source, adapter = dispatch_source
    job, identity, *_ = source
    job.kind = kind
    job.save(update_fields=["kind"])
    settings.INTEGRATIONS = "live"
    settings.MESSAGING_LIVE_WHATSAPP_TEMPLATES = {
        identity.channel_account.external_account_id: {
            "fictional_live_template": {
                "language": "pt_PT",
                "parameter_count": 2,
                "notification_kind": kind,
                "enabled": True,
            }
        }
    }
    result = services.dispatch_notification(job=job)
    replay = services.dispatch_notification(job=job)
    assert result.state == replay.state == "SENT" and result.attempts == 1
    assert Message.objects.get(id=result.message_id).template_name == "fictional_live_template"
    assert len(adapter.outbox) == 1  # injected fake; no network request


def test_live_notification_unknown_outcome_is_not_resent(dispatch_source, settings, monkeypatch):
    source, adapter = dispatch_source
    job, identity, *_ = source
    settings.INTEGRATIONS = "live"
    settings.MESSAGING_LIVE_WHATSAPP_TEMPLATES = {
        identity.channel_account.external_account_id: {
            "fictional_live_template": {
                "language": "pt_PT",
                "parameter_count": 2,
                "notification_kind": "CONFIRMATION",
                "enabled": True,
            }
        }
    }
    calls = []

    def timeout(**kwargs):
        calls.append(kwargs["request_key"])
        raise ProviderUnavailable()

    monkeypatch.setattr(adapter, "send_template", timeout)
    assert services.dispatch_notification(job=job).state == "UNKNOWN"
    assert services.dispatch_notification(job=job).state == "UNKNOWN"
    assert len(calls) == 1 and Message.objects.count() == 1


def test_configured_live_notification_uses_meta_template_payload_without_network(
    dispatch_source, settings, monkeypatch
):
    from apps.integrations import meta_client

    source, _ = dispatch_source
    job, identity, *_ = source
    settings.INTEGRATIONS = "live"
    settings.MESSAGING_LIVE_WHATSAPP_TEMPLATES = {
        identity.channel_account.external_account_id: {
            "fictional_live_template": {
                "language": "pt_PT",
                "parameter_count": 2,
                "notification_kind": "CONFIRMATION",
                "enabled": True,
            }
        }
    }
    calls = []

    def exchange(host, method, path, headers, body):
        calls.append((host, method, path, json.loads(body)))
        return 200, b'{"messages":[{"id":"fictional-meta-message"}]}'

    monkeypatch.setattr(meta_client, "_exchange", exchange)
    client = meta_client.MetaMessaging(access_token="fictional-token")
    monkeypatch.setattr(providers, "messaging", lambda *a, **k: client)
    assert services.dispatch_notification(job=job).state == "SENT"
    assert services.dispatch_notification(job=job).state == "SENT" and len(calls) == 1
    host, method, path, payload = calls[0]
    assert (host, method) == ("graph.facebook.com", "POST")
    assert path.endswith(f"/{identity.channel_account.external_account_id}/messages")
    assert payload["type"] == "template"
    assert payload["template"]["name"] == "fictional_live_template"
    assert payload["template"]["language"] == {"code": "pt_PT"}
    assert len(payload["template"]["components"][0]["parameters"]) == 2


def test_multiple_enabled_live_templates_for_a_kind_fail_closed(dispatch_source, settings):
    source, adapter = dispatch_source
    job, identity, *_ = source
    settings.INTEGRATIONS = "live"
    definition = {
        "language": "pt_PT",
        "parameter_count": 2,
        "notification_kind": "CONFIRMATION",
        "enabled": True,
    }
    settings.MESSAGING_LIVE_WHATSAPP_TEMPLATES = {
        identity.channel_account.external_account_id: {"first": definition, "second": definition}
    }
    result = services.dispatch_notification(job=job)
    assert result.state == "FAILED" and result.error_code == "template_not_available"
    assert not Message.objects.exists() and not adapter.outbox


@pytest.mark.parametrize("purpose", ["MESSAGING", "REMINDERS"])
def test_live_reminder_opt_out_blocks_configured_template(dispatch_source, settings, purpose):
    source, adapter = dispatch_source
    job, identity, _, appointment, _ = source
    job.kind = "REMINDER_24H"
    job.save(update_fields=["kind"])
    settings.INTEGRATIONS = "live"
    settings.MESSAGING_LIVE_WHATSAPP_TEMPLATES = {
        identity.channel_account.external_account_id: {
            "fictional_live_template": {
                "language": "pt_PT",
                "parameter_count": 2,
                "notification_kind": "REMINDER_24H",
                "enabled": True,
            }
        }
    }
    ConsentRecord.objects.create(
        contact=appointment.contact,
        purpose=purpose,
        decision="WITHDRAWN",
        policy_version="fictional-v1",
        source="STAFF",
    )
    result = services.dispatch_notification(job=job)
    assert result.state == "CANCELLED" and result.error_code == "opted_out"
    assert not Message.objects.exists() and not adapter.outbox


def test_obsolete_reminder_is_superseded_even_in_live_mode(dispatch_source, settings):
    source, adapter = configure_reminder(dispatch_source, settings)
    job, _, _, appointment, _ = source
    appointment.state = "CANCELLED"
    appointment.save()
    settings.INTEGRATIONS = "live"
    result = services.dispatch_notification(job=job)
    assert result.state == "SUPERSEDED" and result.error_code == "notification_obsolete"
    assert not Message.objects.exists() and not adapter.outbox


def test_unsynced_reminder_stays_scheduled_in_live_mode(dispatch_source, settings):
    source, adapter = configure_reminder(dispatch_source, settings)
    job, _, _, appointment, _ = source
    appointment.sync_state = "PENDING"
    appointment.save()
    settings.INTEGRATIONS = "live"
    result = services.dispatch_notification(job=job)
    assert result.state == "SCHEDULED" and result.error_code is None
    assert not Message.objects.exists() and not adapter.outbox


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("purpose", ["REMINDERS", "MESSAGING"])
def test_withdrawal_serializes_with_reminder_admission(
    dispatch_source, settings, monkeypatch, staff, purpose
):
    from threading import Event

    from apps.contacts.services import record_consent

    source, adapter = configure_reminder(dispatch_source, settings)
    job, _, _, appointment, _ = source
    checked, release, withdrawal_started, withdrawal_done = Event(), Event(), Event(), Event()
    original = services.check_reminder_consent

    def paused_check(**kwargs):
        allowed = original(**kwargs)
        checked.set()
        assert release.wait(10)
        return allowed

    monkeypatch.setattr(services, "check_reminder_consent", paused_check)

    def send():
        close_old_connections()
        try:
            return services.dispatch_notification(job=job).state
        finally:
            connection.close()

    def withdraw():
        close_old_connections()
        try:
            withdrawal_started.set()
            record_consent(
                contact=appointment.contact,
                purpose=purpose,
                decision="WITHDRAWN",
                policy_version="fictional-v1",
                source="STAFF",
                actor=staff,
            )
            withdrawal_done.set()
        finally:
            connection.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        sending = pool.submit(send)
        assert checked.wait(10)
        writing = pool.submit(withdraw)
        assert withdrawal_started.wait(10)
        assert not withdrawal_done.wait(0.5)
        release.set()
        assert sending.result(timeout=15) == "SENT"
        writing.result(timeout=15)
    assert withdrawal_done.is_set() and len(adapter.outbox) == 1
    monkeypatch.setattr(services, "check_reminder_consent", original)
    assert not services.check_reminder_consent(contact_id=appointment.contact_id)
