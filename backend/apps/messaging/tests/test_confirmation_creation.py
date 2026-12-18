"""Booking-to-Messaging boundary: durable jobs, not synchronous provider sends."""

import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

import pytest
from django.db import close_old_connections, connection
from django.utils import timezone
from django_tasks_db.models import DBTaskResult

from apps.accounts.models import GoogleCalendarConnection
from apps.core.errors import DomainError
from apps.integrations import providers
from apps.integrations.calendar import EventDraft, FakeCalendar
from apps.integrations.errors import ProviderUnavailable
from apps.messaging import services, tasks
from apps.messaging.models import Message
from apps.messaging.tests.test_notification_preparation import prepared_source as prepared_source
from apps.scheduling import services as scheduling
from apps.scheduling.models import Appointment, NotificationJob

pytestmark = pytest.mark.django_db


@pytest.fixture
def creation_source(prepared_source, monkeypatch):
    job, identity, conversation, appointment, account = prepared_source
    job.delete()
    calendar_provider = FakeCalendar()
    monkeypatch.setattr(providers, "calendar", lambda: calendar_provider)
    return identity, conversation, appointment, account, calendar_provider


def queue(source, **options):
    appointment = source[2]
    return services.queue_booking_confirmation(
        appointment_id=appointment.id, requested_by=appointment.created_by, **options
    )


def book(source, key=None):
    appointment = source[2]
    start = timezone.now() + timedelta(days=3)
    return scheduling.book_appointment(
        contact_id=appointment.contact_id,
        calendar_id=appointment.calendar_id,
        starts_at=start,
        ends_at=start + timedelta(minutes=30),
        client_request_key=key or uuid.uuid4(),
        actor=appointment.created_by,
    )


def test_current_booking_creates_one_job_and_at_least_once_durable_work(creation_source):
    first = queue(creation_source)
    again = queue(creation_source)
    assert first.id == again.id and NotificationJob.objects.count() == 1
    assert first.state == "SCHEDULED" and first.due_at == timezone.now()
    assert first.requested_by_id == creation_source[2].created_by_id
    assert first.message_id is None and not Message.objects.exists()
    queued = DBTaskResult.objects.filter(
        task_path="apps.messaging.tasks.dispatch_booking_notification"
    )
    assert queued.count() >= 1
    assert all(row.args_kwargs["args"] == [str(first.id)] for row in queued)


@pytest.mark.parametrize(
    "condition", ["cancelled", "past", "pending", "unsynced", "private", "inactive"]
)
def test_unready_booking_does_not_create_work(creation_source, condition):
    appointment = creation_source[2]
    if condition == "cancelled":
        appointment.state = "CANCELLED"
    elif condition == "past":
        appointment.starts_at -= timedelta(days=2)
        appointment.ends_at -= timedelta(days=2)
    elif condition == "pending":
        appointment.pending_change = {"action": "CANCEL"}
    elif condition == "unsynced":
        appointment.sync_state = "PENDING"
    elif condition == "inactive":
        appointment.calendar.is_active = False
        appointment.calendar.save()
    elif condition == "private":
        appointment.personal_connection = GoogleCalendarConnection.objects.create(
            user=appointment.created_by,
            google_subject="fictional-subject",
            account_email="fictional@example.invalid",
            refresh_token="fictional-refresh",
        )
        appointment.google_subject_at_booking = "fictional-subject"
        appointment.personal_google_calendar_id = "primary"
        appointment.calendar = None
    appointment.save()
    assert queue(creation_source) is None
    assert not NotificationJob.objects.exists() and not DBTaskResult.objects.exists()


def test_shared_sync_does_not_start_first_confirmation_for_untracked_record(creation_source):
    assert queue(creation_source, only_if_tracked=True) is None
    assert not NotificationJob.objects.exists() and not DBTaskResult.objects.exists()


@pytest.mark.parametrize("state", ["SENT", "FAILED", "UNKNOWN", "SENDING"])
def test_repeat_creation_does_not_reset_an_existing_attempt(creation_source, state):
    first = queue(creation_source)
    first.state = state
    first.save()
    queued_before = DBTaskResult.objects.count()
    again = queue(creation_source)
    assert again.id == first.id and again.state == state
    assert DBTaskResult.objects.count() == queued_before and NotificationJob.objects.count() == 1


@pytest.mark.parametrize("old_state", ["SCHEDULED", "UNKNOWN"])
def test_new_version_replaces_only_scheduled_work(creation_source, old_state):
    old = queue(creation_source)
    old.state = old_state
    old.save()
    appointment = creation_source[2]
    appointment.version += 1
    appointment.save()
    current = queue(creation_source, only_if_tracked=True)
    old.refresh_from_db()
    assert current.id != old.id and current.appointment_version == appointment.version
    assert current.state == "SCHEDULED"
    assert old.state == ("SUPERSEDED" if old_state == "SCHEDULED" else "UNKNOWN")


def test_explicit_booking_and_replay_queue_one_current_confirmation(creation_source):
    key = uuid.uuid4()
    appointment = book(creation_source, key)
    replay = book(creation_source, key)
    job = NotificationJob.objects.get(appointment=appointment, kind="CONFIRMATION")
    assert replay.id == appointment.id and job.appointment_version == appointment.version
    assert job.state == "SCHEDULED" and job.requested_by_id == appointment.created_by_id
    assert not Message.objects.exists()


def test_uncertain_calendar_create_queues_only_after_safe_booking_recovery(
    creation_source, monkeypatch
):
    provider = creation_source[4]
    real = provider.create_event
    key = uuid.uuid4()

    def uncertain(**kwargs):
        real(**kwargs)
        raise ProviderUnavailable()

    with monkeypatch.context() as patch:
        patch.setattr(provider, "create_event", uncertain)
        with pytest.raises(DomainError):
            book(creation_source, key)
    assert not NotificationJob.objects.exists()
    recovered = book(creation_source, key)
    assert (
        recovered.sync_state == "SYNCED"
        and NotificationJob.objects.filter(appointment=recovered, kind="CONFIRMATION").count() == 1
    )
    assert len(provider.events[recovered.calendar.google_calendar_id]) == 1


def test_job_queue_failure_rolls_back_confirmation_finalization_and_recovers_booking(
    creation_source, monkeypatch
):
    key = uuid.uuid4()

    class UnavailableTask:
        def using(self, **kwargs):
            return self

        def enqueue(self, *args, **kwargs):
            raise RuntimeError("fictional task-store failure")

    with monkeypatch.context() as patch:
        patch.setattr(tasks, "dispatch_booking_notification", UnavailableTask())
        with pytest.raises(RuntimeError):
            book(creation_source, key)
    reserved = Appointment.objects.get(client_request_key=key)
    assert reserved.sync_state == "PENDING" and not NotificationJob.objects.exists()
    recovered = book(creation_source, key)
    assert recovered.id == reserved.id and recovered.sync_state == "SYNCED"
    assert NotificationJob.objects.filter(appointment=recovered, kind="CONFIRMATION").count() == 1


def test_reschedule_replaces_and_cancel_suppresses_tracked_confirmation(creation_source):
    appointment = book(creation_source)
    old = NotificationJob.objects.get(appointment=appointment, kind="CONFIRMATION")
    changed = scheduling.reschedule_appointment(
        appointment=appointment,
        expected_version=appointment.version,
        starts_at=appointment.starts_at + timedelta(hours=1),
        ends_at=appointment.ends_at + timedelta(hours=1),
        actor=appointment.created_by,
    )
    old.refresh_from_db()
    current = NotificationJob.objects.get(
        appointment=changed, appointment_version=changed.version, kind="CONFIRMATION"
    )
    assert old.state == "SUPERSEDED" and current.state == "SCHEDULED"
    cancelled = scheduling.cancel_appointment(
        appointment=changed,
        expected_version=changed.version,
        actor=changed.created_by,
        reason="Cancelamento fictício.",
    )
    current.refresh_from_db()
    assert cancelled.state == "CANCELLED" and current.state == "SUPERSEDED"
    assert NotificationJob.objects.filter(appointment=appointment, kind="CONFIRMATION").count() == 2


def test_shared_google_update_replaces_only_previously_tracked_confirmation(creation_source):
    appointment = book(creation_source)
    provider = creation_source[4]
    original = NotificationJob.objects.get(appointment=appointment, kind="CONFIRMATION")
    old_reminder = NotificationJob.objects.get(appointment=appointment, kind="REMINDER_24H")
    provider.update_event(
        calendar_id=appointment.calendar.google_calendar_id,
        event_id=appointment.google_event_id,
        etag=appointment.google_etag,
        draft=EventDraft(
            "Consulta fictícia",
            appointment.starts_at + timedelta(hours=1),
            appointment.ends_at + timedelta(hours=1),
        ),
    )
    scheduling.sync_calendar(calendar_id=appointment.calendar_id)
    appointment.refresh_from_db()
    original.refresh_from_db()
    old_reminder.refresh_from_db()
    assert original.state == "SUPERSEDED"
    assert old_reminder.state == "SUPERSEDED"
    assert (
        NotificationJob.objects.filter(
            appointment=appointment,
            appointment_version=appointment.version,
            kind="REMINDER_24H",
            state="SCHEDULED",
        ).count()
        == 1
    )
    assert (
        NotificationJob.objects.filter(
            appointment=appointment,
            appointment_version=appointment.version,
            state="SCHEDULED",
            kind="CONFIRMATION",
        ).count()
        == 1
    )
    assert not NotificationJob.objects.filter(appointment=creation_source[2]).exists()


def test_explicit_clinic_export_queues_once_after_sync(creation_source):
    appointment = creation_source[2]
    appointment.starts_at = timezone.now() + timedelta(days=3)
    appointment.ends_at = appointment.starts_at + timedelta(minutes=30)
    appointment.sync_state = "PENDING"
    appointment.google_event_id = None
    appointment.save()
    exported = scheduling.export_backend_appointment(
        appointment_id=appointment.id,
        expected_version=appointment.version,
        target_calendar_id=appointment.calendar_id,
        actor=appointment.created_by,
    )
    replay = scheduling.export_backend_appointment(
        appointment_id=appointment.id,
        expected_version=1,
        target_calendar_id=appointment.calendar_id,
        actor=appointment.created_by,
    )
    assert replay.id == exported.id
    assert (
        NotificationJob.objects.filter(
            appointment=exported, appointment_version=exported.version, kind="CONFIRMATION"
        ).count()
        == 1
    )
    assert (
        NotificationJob.objects.filter(
            appointment=exported, appointment_version=exported.version, kind="REMINDER_24H"
        ).count()
        == 1
    )


@pytest.mark.django_db(transaction=True)
def test_five_creation_workers_share_one_current_job(creation_source):
    barrier = Barrier(5)

    def worker():
        close_old_connections()
        try:
            barrier.wait(timeout=10)
            return queue(creation_source).id
        finally:
            connection.close()

    with ThreadPoolExecutor(max_workers=5) as pool:
        results = [f.result(timeout=15) for f in [pool.submit(worker) for _ in range(5)]]
    assert (
        len(set(results)) == 1
        and NotificationJob.objects.count() == 1
        and not Message.objects.exists()
    )


@pytest.mark.parametrize("marker", [None, "provider_unreachable"])
def test_version_replacement_preserves_old_bound_message(creation_source, marker):
    identity, _, appointment, *_ = creation_source
    old = queue(creation_source)
    message = services.prepare_notification_message(
        job_id=old.id,
        identity_id=identity.id,
        template_name="fictional_booking",
        language="pt_PT",
    )
    old.refresh_from_db()
    if marker:
        message.error_code = marker
        message.save(update_fields=["error_code"])
        old.error_code, old.attempts = marker, 1
        old.due_at = timezone.now() + timedelta(minutes=1)
        old.save()
    snapshot = (
        message.state,
        message.error_code,
        message.body,
        message.template_payload,
        message.client_request_key,
        message.sent_by_id,
        message.appointment_id,
    )
    appointment.version += 1
    appointment.starts_at += timedelta(hours=1)
    appointment.ends_at += timedelta(hours=1)
    appointment.save()

    current = queue(creation_source, only_if_tracked=True)
    old.refresh_from_db()
    message.refresh_from_db()
    assert old.state == "SUPERSEDED" and current.state == "SCHEDULED"
    assert current.message_id is None and current.appointment_version == appointment.version
    assert (
        message.state,
        message.error_code,
        message.body,
        message.template_payload,
        message.client_request_key,
        message.sent_by_id,
        message.appointment_id,
    ) == snapshot


def test_reminder_planning_persists_one_version_and_delays_worker(creation_source):
    appointment = creation_source[2]
    appointment.starts_at = timezone.now() + timedelta(days=3)
    appointment.ends_at = appointment.starts_at + timedelta(minutes=30)
    appointment.save()
    first = services.queue_booking_reminder(
        appointment_id=appointment.id, booked_at=timezone.now(), requested_by=appointment.created_by
    )
    again = services.queue_booking_reminder(
        appointment_id=appointment.id, booked_at=timezone.now(), requested_by=appointment.created_by
    )
    assert first.id == again.id
    assert first.kind == "REMINDER_24H" and first.due_at == appointment.starts_at - timedelta(
        days=1
    )
    assert NotificationJob.objects.filter(appointment=appointment, kind="REMINDER_24H").count() == 1
    assert DBTaskResult.objects.filter(
        task_path="apps.messaging.tasks.dispatch_booking_notification"
    ).exists()


def test_late_reminder_is_not_created(creation_source):
    appointment = creation_source[2]
    result = services.queue_booking_reminder(
        appointment_id=appointment.id, booked_at=timezone.now(), requested_by=appointment.created_by
    )
    assert result is None
    assert not NotificationJob.objects.filter(kind="REMINDER_24H").exists()


def test_replanning_a_new_version_supersedes_only_old_scheduled_reminder(creation_source):
    appointment = creation_source[2]
    appointment.starts_at = timezone.now() + timedelta(days=3)
    appointment.ends_at = appointment.starts_at + timedelta(minutes=30)
    appointment.save()
    old = services.queue_booking_reminder(appointment_id=appointment.id, booked_at=timezone.now())
    appointment.version += 1
    appointment.starts_at += timedelta(hours=2)
    appointment.ends_at += timedelta(hours=2)
    appointment.save()
    new = services.queue_booking_reminder(appointment_id=appointment.id, booked_at=timezone.now())
    old.refresh_from_db()
    assert old.state == "SUPERSEDED" and new.state == "SCHEDULED"
    assert new.appointment_version == appointment.version and new.id != old.id


def test_ambiguous_time_creates_one_nondispatchable_staff_review(
    creation_source, staff_client, monkeypatch
):
    from datetime import UTC, datetime

    from apps.journey.models import FollowUp
    from apps.messaging.models import NotificationFollowUp

    monkeypatch.setattr(
        providers, "messaging", lambda *a, **k: pytest.fail("No provider call permitted")
    )
    appointment = creation_source[2]
    appointment.starts_at = datetime(2026, 10, 26, 1, 30, tzinfo=UTC)
    appointment.ends_at = appointment.starts_at + timedelta(minutes=30)
    appointment.save()
    booked = datetime(2026, 10, 23, 9, tzinfo=UTC)
    first = services.queue_booking_reminder(
        appointment_id=appointment.id, booked_at=booked, requested_by=appointment.created_by
    )
    again = services.queue_booking_reminder(
        appointment_id=appointment.id, booked_at=booked, requested_by=appointment.created_by
    )
    assert (
        first.id == again.id
        and first.state == "FAILED"
        and first.error_code == "reminder_schedule_review"
    )
    assert first.due_at == timezone.now()
    assert first.message_id is None and not Message.objects.exists()
    assert NotificationFollowUp.objects.filter(job=first).count() == 1
    queued = DBTaskResult.objects.filter(
        task_path="apps.messaging.tasks.create_notification_follow_up"
    )
    assert queued.count() == 1 and queued.first().args_kwargs["args"] == [str(first.id)]
    tasks.create_notification_follow_up.call(str(first.id))
    task = NotificationFollowUp.objects.get(job=first).task
    assert task.title == "Rever horário do lembrete" and task.state == FollowUp.State.OPEN
    assert services.ensure_notification_follow_up(job_id=first.id).task_id == task.id
    rows = staff_client.get("/api/v1/messaging/attention").json()["results"]
    assert (
        next(row for row in rows if row["id"] == str(first.id))["reason"]
        == "REMINDER_SCHEDULE_REVIEW"
    )
    assert services.dispatch_notification(job=first).state == "FAILED"
    assert not Message.objects.exists()


@pytest.mark.django_db(transaction=True)
def test_five_workers_plan_one_reminder(creation_source):
    appointment = creation_source[2]
    appointment.starts_at = timezone.now() + timedelta(days=3)
    appointment.ends_at = appointment.starts_at + timedelta(minutes=30)
    appointment.save()
    booked = timezone.now()
    barrier = Barrier(5)

    def worker():
        close_old_connections()
        try:
            barrier.wait(timeout=10)
            return services.queue_booking_reminder(
                appointment_id=appointment.id, booked_at=booked
            ).id
        finally:
            connection.close()

    with ThreadPoolExecutor(max_workers=5) as pool:
        futures = [pool.submit(worker) for _ in range(5)]
        ids = [f.result(timeout=30) for f in futures]
    assert len(set(ids)) == 1
    assert NotificationJob.objects.filter(kind="REMINDER_24H", appointment=appointment).count() == 1


def test_reminder_requires_aware_reference_even_when_booking_cancelled(creation_source):
    from datetime import datetime

    appointment = creation_source[2]
    appointment.state = "CANCELLED"
    appointment.save()
    with pytest.raises(ValueError):
        services.queue_booking_reminder(
            appointment_id=appointment.id, booked_at=datetime(2026, 9, 24)
        )


@pytest.mark.parametrize("state", ["SCHEDULED", "SENT", "FAILED", "UNKNOWN", "SENDING"])
def test_reminder_replay_and_new_version_preserve_previous_attempt(creation_source, state):
    appointment = creation_source[2]
    appointment.starts_at = timezone.now() + timedelta(days=3)
    appointment.ends_at = appointment.starts_at + timedelta(minutes=30)
    appointment.save()
    booked = timezone.now()
    old = services.queue_booking_reminder(appointment_id=appointment.id, booked_at=booked)
    due = old.due_at
    old.state = state
    old.save()
    before = DBTaskResult.objects.count()
    replay = services.queue_booking_reminder(
        appointment_id=appointment.id, booked_at=appointment.starts_at - timedelta(hours=1)
    )
    assert replay.id == old.id and replay.due_at == due and replay.state == state
    assert DBTaskResult.objects.count() == before + (1 if state == "SCHEDULED" else 0)
    appointment.version += 1
    appointment.starts_at += timedelta(hours=2)
    appointment.ends_at += timedelta(hours=2)
    appointment.save()
    new = services.queue_booking_reminder(appointment_id=appointment.id, booked_at=booked)
    old.refresh_from_db()
    assert old.state == ("SUPERSEDED" if state == "SCHEDULED" else state)
    assert old.due_at == due and new.id != old.id


def test_reminder_task_is_delayed_until_due(creation_source):
    appointment = creation_source[2]
    appointment.starts_at = timezone.now() + timedelta(days=3)
    appointment.ends_at = appointment.starts_at + timedelta(minutes=30)
    appointment.save()
    reminder = services.queue_booking_reminder(
        appointment_id=appointment.id, booked_at=timezone.now()
    )
    queued = DBTaskResult.objects.get(
        task_path="apps.messaging.tasks.dispatch_booking_notification"
    )
    assert queued.run_after == reminder.due_at
    assert queued.args_kwargs["args"] == [str(reminder.id)]


def test_review_with_unavailable_owner_reports_both_conditions(creation_source, staff_client):
    from datetime import UTC, datetime

    from apps.accounts.models import User

    appointment = creation_source[2]
    appointment.starts_at = datetime(2026, 10, 26, 1, 30, tzinfo=UTC)
    appointment.ends_at = appointment.starts_at + timedelta(minutes=30)
    appointment.save()
    owner = creation_source[1].assigned_to
    owner.is_active = False
    owner.save(update_fields=["is_active"])
    creator = appointment.created_by
    creator.is_active = False
    creator.save(update_fields=["is_active"])
    staff_client.force_login(User.objects.create_user(username="fictional-reviewer"))
    job = services.queue_booking_reminder(
        appointment_id=appointment.id, booked_at=datetime(2026, 10, 23, 9, tzinfo=UTC)
    )
    source = services.ensure_notification_follow_up(job_id=job.id)
    assert source.task_id is None and source.error_code == "owner_unavailable"
    row = next(
        r
        for r in staff_client.get("/api/v1/messaging/attention").json()["results"]
        if r["id"] == str(job.id)
    )
    assert row["reason"] == "REMINDER_REVIEW_OWNER_UNAVAILABLE" and row["can_recheck"]


def test_booking_replay_creates_one_confirmation_and_one_delayed_reminder(creation_source):
    key = uuid.uuid4()
    appointment = book(creation_source, key)
    replay = book(creation_source, key)
    assert replay.id == appointment.id
    jobs = NotificationJob.objects.filter(appointment=appointment)
    assert jobs.filter(kind="CONFIRMATION").count() == 1
    reminder = jobs.get(kind="REMINDER_24H")
    assert reminder.state == "SCHEDULED" and reminder.due_at == appointment.starts_at - timedelta(
        days=1
    )


def test_booking_reminder_replaced_on_reschedule_and_cancelled(creation_source):
    appointment = book(creation_source)
    old = NotificationJob.objects.get(appointment=appointment, kind="REMINDER_24H")
    changed = scheduling.reschedule_appointment(
        appointment=appointment,
        expected_version=appointment.version,
        starts_at=appointment.starts_at + timedelta(hours=2),
        ends_at=appointment.ends_at + timedelta(hours=2),
        actor=appointment.created_by,
    )
    old.refresh_from_db()
    current = NotificationJob.objects.get(
        appointment=changed, kind="REMINDER_24H", appointment_version=changed.version
    )
    assert old.state == "SUPERSEDED" and current.state == "SCHEDULED"
    scheduling.cancel_appointment(
        appointment=changed,
        expected_version=changed.version,
        actor=changed.created_by,
        reason="Teste fictício",
    )
    current.refresh_from_db()
    assert current.state == "SUPERSEDED"


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("scenario", ["normal", "cancel", "reschedule", "optout"])
def test_booking_reminder_through_database_worker(creation_source, settings, monkeypatch, scenario):
    """The delayed worker must use current booking and consent, not its original snapshot."""
    from datetime import UTC, datetime

    import time_machine
    from django.core.management import call_command

    from apps.contacts.services import record_consent
    from apps.integrations.meta import FakeMessaging

    identity, _, _, _, _ = creation_source
    catalog = settings.MESSAGING_MOCK_WHATSAPP_TEMPLATES[
        identity.channel_account.external_account_id
    ]
    catalog["fictional_booking"]["notification_kind"] = "CONFIRMATION"
    catalog["fictional_reminder"] = {
        "language": "pt_PT",
        "parameter_count": 2,
        "simulated_approval": True,
        "notification_kind": "REMINDER_24H",
    }
    adapter = FakeMessaging()
    monkeypatch.setattr(providers, "messaging", lambda *a, **k: adapter)
    now = datetime(2026, 9, 24, 9, tzinfo=UTC)
    with time_machine.travel(now, tick=False) as clock:
        appointment = book(creation_source)
        reminder = NotificationJob.objects.get(appointment=appointment, kind="REMINDER_24H")
        call_command("db_worker", batch=True, reload=False, startup_delay=False, verbosity=0)
        assert len(adapter.outbox) == 1  # confirmation only
        if scenario == "cancel":
            scheduling.cancel_appointment(
                appointment=appointment,
                expected_version=appointment.version,
                actor=appointment.created_by,
                reason="Teste fictício",
            )
        elif scenario == "reschedule":
            appointment = scheduling.reschedule_appointment(
                appointment=appointment,
                expected_version=appointment.version,
                starts_at=appointment.starts_at + timedelta(hours=2),
                ends_at=appointment.ends_at + timedelta(hours=2),
                actor=appointment.created_by,
            )
            call_command("db_worker", batch=True, reload=False, startup_delay=False, verbosity=0)
        elif scenario == "optout":
            record_consent(
                contact=appointment.contact,
                purpose="REMINDERS",
                decision="WITHDRAWN",
                policy_version="fictional-v1",
                source="STAFF",
                actor=appointment.created_by,
            )
        baseline = len(adapter.outbox)
        clock.shift(timedelta(days=2))
        call_command("db_worker", batch=True, reload=False, startup_delay=False, verbosity=0)
        reminder.refresh_from_db()
        assert (
            reminder.state
            == {
                "normal": "SENT",
                "cancel": "SUPERSEDED",
                "reschedule": "SUPERSEDED",
                "optout": "CANCELLED",
            }[scenario]
        )
        assert len(adapter.outbox) == baseline + (scenario == "normal")
        if scenario == "optout":
            assert reminder.error_code == "opted_out" and reminder.message_id is None
        if scenario == "reschedule":
            replacement = NotificationJob.objects.get(
                appointment=appointment,
                kind="REMINDER_24H",
                appointment_version=appointment.version,
            )
            assert replacement.state == "SCHEDULED"
            clock.shift(timedelta(hours=2))
            call_command("db_worker", batch=True, reload=False, startup_delay=False, verbosity=0)
            replacement.refresh_from_db()
            assert replacement.state == "SENT" and replacement.attempts == 1
            assert len(adapter.outbox) == baseline + 1
        call_command("db_worker", batch=True, reload=False, startup_delay=False, verbosity=0)
        assert len(adapter.outbox) == baseline + (scenario in {"normal", "reschedule"})
        assert Message.objects.filter(
            appointment=appointment, template_name="fictional_reminder"
        ).count() == (1 if scenario in {"normal", "reschedule"} else 0)


def test_booking_at_24_hour_limit_creates_no_reminder(creation_source):
    appointment = creation_source[2]
    appointment.starts_at = timezone.now() + timedelta(days=10)
    appointment.ends_at = appointment.starts_at + timedelta(minutes=30)
    appointment.save()
    start = timezone.now() + timedelta(hours=24)
    created = scheduling.book_appointment(
        contact_id=appointment.contact_id,
        calendar_id=appointment.calendar_id,
        starts_at=start,
        ends_at=start + timedelta(minutes=30),
        client_request_key=uuid.uuid4(),
        actor=appointment.created_by,
    )
    assert NotificationJob.objects.filter(appointment=created, kind="CONFIRMATION").exists()
    assert not NotificationJob.objects.filter(appointment=created, kind="REMINDER_24H").exists()


def test_booking_hook_persists_ambiguous_time_review(creation_source, staff_client):
    from datetime import UTC, datetime

    from apps.messaging.models import NotificationFollowUp

    existing = creation_source[2]
    start = datetime(2026, 10, 26, 1, 30, tzinfo=UTC)
    booked = scheduling.book_appointment(
        contact_id=existing.contact_id,
        calendar_id=existing.calendar_id,
        starts_at=start,
        ends_at=start + timedelta(minutes=30),
        client_request_key=uuid.uuid4(),
        actor=existing.created_by,
    )
    review = NotificationJob.objects.get(appointment=booked, kind="REMINDER_24H")
    assert review.state == "FAILED" and review.error_code == "reminder_schedule_review"
    assert NotificationFollowUp.objects.filter(job=review).exists()
    row = next(
        r
        for r in staff_client.get("/api/v1/messaging/attention").json()["results"]
        if r["id"] == str(review.id)
    )
    assert row["reason"] == "REMINDER_SCHEDULE_REVIEW" and review.message_id is None


def test_shared_sync_updates_untracked_booking_without_starting_messaging(creation_source):
    appointment = creation_source[2]
    provider = creation_source[4]
    calendar_id = appointment.calendar.google_calendar_id
    event = provider.create_event(
        calendar_id=calendar_id,
        request_key=uuid.uuid4(),
        draft=EventDraft("Consulta fictícia", appointment.starts_at, appointment.ends_at),
    )
    appointment.google_event_id = event.event_id
    appointment.google_etag = event.etag
    appointment.save()
    changed_start = appointment.starts_at + timedelta(hours=2)
    provider.update_event(
        calendar_id=calendar_id,
        event_id=event.event_id,
        etag=event.etag,
        draft=EventDraft(
            "Consulta fictícia", changed_start, appointment.ends_at + timedelta(hours=2)
        ),
    )
    before = appointment.version
    scheduling.sync_calendar(calendar_id=appointment.calendar_id)
    appointment.refresh_from_db()
    assert appointment.version == before + 1 and appointment.starts_at == changed_start
    assert not NotificationJob.objects.filter(appointment=appointment).exists()


@pytest.mark.parametrize("change", ["CANCELLED", "RESCHEDULED"])
@pytest.mark.parametrize("task_created", [False, True])
def test_stale_schedule_review_is_honest_and_never_creates_new_task(
    creation_source, staff_client, change, task_created
):
    from datetime import UTC, datetime

    from apps.journey.models import FollowUp
    from apps.messaging.models import NotificationFollowUp

    appointment = creation_source[2]
    appointment.starts_at = datetime(2026, 10, 26, 1, 30, tzinfo=UTC)
    appointment.ends_at = appointment.starts_at + timedelta(minutes=30)
    appointment.save()
    job = services.queue_booking_reminder(
        appointment_id=appointment.id, booked_at=datetime(2026, 10, 23, 9, tzinfo=UTC)
    )
    if task_created:
        assert services.ensure_notification_follow_up(job_id=job.id).task_id
    if change == "CANCELLED":
        appointment.state = "CANCELLED"
    else:
        appointment.version += 1
    appointment.save()
    source = services.ensure_notification_follow_up(job_id=job.id)
    assert bool(source.task_id) is task_created
    assert FollowUp.objects.count() == int(task_created)
    response = staff_client.get("/api/v1/messaging/attention")
    row = next(r for r in response.json()["results"] if r["id"] == str(job.id))
    assert row["reason"] == "REMINDER_REVIEW_OBSOLETE" and not row["can_recheck"]
    assert (
        staff_client.post(
            f"/api/v1/notification-jobs/{job.id}/follow-up", {}, content_type="application/json"
        ).status_code
        == 400
    )
    assert NotificationFollowUp.objects.filter(job=job).count() == 1
