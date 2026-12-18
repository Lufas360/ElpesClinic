"""One durable, honestly authored staff follow-up per failed notification."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier, Event
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.db import close_old_connections, connection, transaction
from django.utils import timezone
from django_tasks_db.models import DBTaskResult
from psycopg import sql as postgres_sql

from apps.accounts.models import User
from apps.contacts.models import ANONYMIZED_NAME, Contact
from apps.core.errors import ConflictError
from apps.core.models import AuditEvent
from apps.integrations.errors import ProviderRejected, ProviderUnavailable
from apps.journey.models import FollowUp
from apps.messaging import models, services
from apps.messaging.tests.test_notification_preparation import (
    dispatch_source as dispatch_source,
)
from apps.messaging.tests.test_notification_preparation import (
    prepared_source as prepared_source,
)
from apps.scheduling.models import NotificationJob

pytestmark = pytest.mark.django_db


def fail(dispatch_source, monkeypatch):
    source, adapter = dispatch_source
    calls = []

    def rejected(**kwargs):
        calls.append(kwargs["request_key"])
        raise ProviderRejected()

    monkeypatch.setattr(adapter, "send_template", rejected)
    result = services.dispatch_notification(job=source[0])
    assert result.state == "FAILED" and len(calls) == 1
    return source, calls


def ensure(source):
    return services.ensure_notification_follow_up(job_id=source[0].id)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("outcome", ["rejected", "unknown"])
def test_reminder_worker_routes_failure_to_attention_without_resending(
    dispatch_source, settings, monkeypatch, staff_client, outcome
):
    """The real queue must expose a failure without treating uncertainty as failure."""
    from django.core.management import call_command

    from apps.messaging.tasks import dispatch_booking_notification

    source, adapter = dispatch_source
    job, identity, conversation, appointment, _ = source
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
    calls = []

    def fail_send(**kwargs):
        calls.append(kwargs["request_key"])
        raise ProviderRejected() if outcome == "rejected" else ProviderUnavailable()

    monkeypatch.setattr(adapter, "send_template", fail_send)
    dispatch_booking_notification.enqueue(str(job.id))
    call_command("db_worker", batch=True, reload=False, startup_delay=False, verbosity=0)
    job.refresh_from_db()
    assert job.state == ("FAILED" if outcome == "rejected" else "UNKNOWN")
    assert len(calls) == 1
    response = staff_client.get("/api/v1/messaging/attention")
    assert response.status_code == 200
    assert response.json()["team_count"] == 1
    row = next(item for item in response.json()["results"] if item["id"] == str(job.id))
    if outcome == "rejected":
        source = models.NotificationFollowUp.objects.get(job=job)
        assert source.task_id and row["task"] == str(source.task_id)
        assert source.task.owner_id == conversation.assigned_to_id
        assert source.task.contact_id == appointment.contact_id
        assert source.task.due_at == timezone.now() + timedelta(hours=1)
        assert row["reason"] == "DELIVERY_FAILED"
        staff_client.force_login(conversation.assigned_to)
        personal = staff_client.get("/api/v1/messaging/attention", {"scope": "MINE"}).json()
        assert personal["mine_count"] == 1 and personal["results"][0]["id"] == str(job.id)
    else:
        assert row["reason"] == "UNKNOWN_OUTCOME" and row["task"] is None
        assert not row["can_recheck"] and not models.NotificationFollowUp.objects.exists()
        assert not DBTaskResult.objects.filter(
            task_path="apps.messaging.tasks.dispatch_booking_notification",
            args_kwargs__args=[str(job.id)],
            status="READY",
        ).exists()  # includes delayed retries, not only tasks due now
    dispatch_booking_notification.enqueue(str(job.id))
    call_command("db_worker", batch=True, reload=False, startup_delay=False, verbosity=0)
    assert len(calls) == 1 and FollowUp.objects.count() == (outcome == "rejected")


def test_failure_queues_one_source_then_worker_creates_one_system_task(
    dispatch_source, monkeypatch
):
    source, calls = fail(dispatch_source, monkeypatch)
    job, _, conversation, appointment, _ = source
    link = models.NotificationFollowUp.objects.get(job=job)
    assert link.task_id is None and FollowUp.objects.count() == 0
    assert (
        DBTaskResult.objects.filter(
            task_path="apps.messaging.tasks.create_notification_follow_up"
        ).count()
        == 1
    )
    task = ensure(source).task
    assert ensure(source).task_id == task.id
    services.dispatch_notification(job=job)
    assert (
        len(calls) == models.NotificationFollowUp.objects.count() == FollowUp.objects.count() == 1
    )
    assert task.owner_id == conversation.assigned_to_id and task.created_by_id is None
    assert task.contact_id == appointment.contact_id and task.waiting_on == "CLINIC"
    assert (
        AuditEvent.objects.get(entity_type="journey.followup", entity_id=task.id).actor_id is None
    )
    assert task.due_at == timezone.now() + timedelta(hours=1)


@pytest.mark.parametrize("missing", ["identity", "template"])
def test_refusal_without_message_still_has_assigned_work(dispatch_source, settings, missing):
    source, _ = dispatch_source
    job, identity, conversation, _, _ = source
    if missing == "identity":
        identity.contact = None
        identity.link_state = "UNLINKED"
        identity.save()
    else:
        settings.MESSAGING_MOCK_WHATSAPP_TEMPLATES = {}
    result = services.dispatch_notification(job=job)
    assert result.state == "FAILED" and not models.Message.objects.exists()
    link = ensure(source)
    assert link.task.owner_id == (
        job.requested_by_id if missing == "identity" else conversation.assigned_to_id
    )
    assert link.task.created_by_id is None


@pytest.mark.parametrize(
    "state", ["SCHEDULED", "SENDING", "UNKNOWN", "SENT", "CANCELLED", "SUPERSEDED"]
)
def test_nonfailure_never_creates_work(prepared_source, state):
    job = prepared_source[0]
    job.state = state
    job.save()
    assert ensure(prepared_source) is None
    assert not models.NotificationFollowUp.objects.exists() and not FollowUp.objects.exists()


def test_timeout_has_no_failure_task_and_is_never_resent(dispatch_source, monkeypatch):
    source, adapter = dispatch_source
    calls = []

    def unknown(**kwargs):
        calls.append(kwargs["request_key"])
        raise ProviderUnavailable()

    monkeypatch.setattr(adapter, "send_template", unknown)
    assert services.dispatch_notification(job=source[0]).state == "UNKNOWN"
    assert ensure(source) is None
    assert services.dispatch_notification(job=source[0]).state == "UNKNOWN" and len(calls) == 1


@pytest.mark.parametrize("unavailable", ["unassigned", "inactive", "requester", "all"])
def test_active_recipient_fallback_and_recoverable_no_owner(
    dispatch_source, monkeypatch, unavailable
):
    source, _ = fail(dispatch_source, monkeypatch)
    job, _, conversation, appointment, _ = source
    requester = User.objects.create_user(username="fictional-send-requester")
    job.requested_by = requester
    job.save()
    if unavailable == "unassigned":
        conversation.assigned_to = None
        conversation.save()
    else:
        User.objects.filter(pk=conversation.assigned_to_id).update(is_active=False)
    if unavailable in {"requester", "all"}:
        requester.is_active = False
        requester.save()
    if unavailable == "all":
        User.objects.filter(pk=appointment.created_by_id).update(is_active=False)
    link = ensure(source)
    if unavailable == "all":
        assert link.task_id is None and link.error_code == "owner_unavailable"
        User.objects.filter(pk=appointment.created_by_id).update(is_active=True)
        assert ensure(source).task.owner_id == appointment.created_by_id
    else:
        expected = appointment.created_by_id if unavailable == "requester" else requester.id
        assert link.task.owner_id == expected


@pytest.mark.parametrize("offset", [30, -5])
def test_deadline_never_exceeds_start_even_when_already_past(dispatch_source, monkeypatch, offset):
    source, _ = fail(dispatch_source, monkeypatch)
    appointment = source[3]
    appointment.starts_at = timezone.now() + timedelta(minutes=offset)
    appointment.ends_at = appointment.starts_at + timedelta(minutes=30)
    appointment.save()
    assert ensure(source).task.due_at == appointment.starts_at


def test_delayed_worker_does_not_restart_the_failure_clock(
    dispatch_source, monkeypatch, time_machine
):
    source, _ = fail(dispatch_source, monkeypatch)
    expected = timezone.now() + timedelta(hours=1)
    time_machine.move_to(timezone.now() + timedelta(minutes=40), tick=False)
    assert ensure(source).task.due_at == expected
    time_machine.move_to(timezone.now() + timedelta(hours=2), tick=False)
    assert ensure(source).task.due_at == expected


@pytest.mark.parametrize("state", ["archived", "merged", "anonymized"])
def test_unavailable_contact_preserves_source_for_recovery(dispatch_source, monkeypatch, state):
    source, _ = fail(dispatch_source, monkeypatch)
    contact = source[3].contact
    if state == "archived":
        contact.archived_at = timezone.now()
    elif state == "merged":
        contact.merged_into = Contact.objects.create(display_name="Outro fictício", source="MANUAL")
    else:
        contact.display_name = ANONYMIZED_NAME
        contact.phone = contact.citizen_card = None
        contact.anonymized_at = timezone.now()
    contact.save()
    link = ensure(source)
    assert link.task_id is None and link.error_code == "contact_unavailable"
    assert not FollowUp.objects.exists()


def test_task_failure_leaves_durable_source_and_recovery_creates_once(dispatch_source, monkeypatch):
    source, _ = fail(dispatch_source, monkeypatch)
    with (
        patch(
            "apps.journey.services.record_audit",
            side_effect=RuntimeError("fictional audit failure"),
        ),
        pytest.raises(RuntimeError),
    ):
        ensure(source)
    assert models.NotificationFollowUp.objects.get(job=source[0]).task_id is None
    assert not FollowUp.objects.exists()
    assert ensure(source).task_id and FollowUp.objects.count() == 1


def test_manual_first_task_is_adopted_with_original_author(dispatch_source, monkeypatch, staff):
    source, _ = fail(dispatch_source, monkeypatch)
    message = models.Message.objects.get()
    due = timezone.now() + timedelta(minutes=20)
    task = services.create_message_follow_up(message=message, owner=staff, due_at=due, actor=staff)
    assert ensure(source).task_id == task.id and FollowUp.objects.count() == 1
    task.refresh_from_db()
    assert task.created_by_id == staff.id and task.due_at == due


def test_automatic_first_matching_manual_request_reuses_task(dispatch_source, monkeypatch, staff):
    source, _ = fail(dispatch_source, monkeypatch)
    task = ensure(source).task
    message = models.Message.objects.get()
    replay = services.create_message_follow_up(
        message=message, owner=task.owner, due_at=task.due_at, actor=staff
    )
    assert replay.id == task.id and FollowUp.objects.count() == 1
    assert models.MessageFollowUp.objects.get(message=message).task_id == task.id
    assert task.created_by_id is None


def test_conflicting_manual_request_cannot_create_second_task(dispatch_source, monkeypatch, staff):
    source, _ = fail(dispatch_source, monkeypatch)
    task = ensure(source).task
    with pytest.raises(ConflictError):
        services.create_message_follow_up(
            message=models.Message.objects.get(), owner=staff, due_at=task.due_at, actor=staff
        )
    assert FollowUp.objects.count() == 1 and not models.MessageFollowUp.objects.exists()


def test_repeated_worker_preserves_explicit_task_changes(dispatch_source, monkeypatch, staff):
    source, _ = fail(dispatch_source, monkeypatch)
    task = ensure(source).task
    task.owner, task.state, task.completed_at = staff, "DONE", timezone.now()
    task.save()
    replay = ensure(source).task
    assert replay.owner_id == staff.id and replay.state == "DONE"
    assert FollowUp.objects.count() == 1


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("manual", [False, True])
def test_five_workers_and_staff_share_one_task(dispatch_source, monkeypatch, staff, manual):
    source, _ = fail(dispatch_source, monkeypatch)
    barrier = Barrier(5)
    message = models.Message.objects.get()
    due_at = models.NotificationFollowUp.objects.get(job=source[0]).due_at
    owner = source[2].assigned_to

    def worker(index):
        close_old_connections()
        try:
            barrier.wait(timeout=10)
            if manual and index % 2:
                return services.create_message_follow_up(
                    message=message, owner=owner, due_at=due_at, actor=staff
                ).id
            return ensure(source).task_id
        finally:
            connection.close()

    with ThreadPoolExecutor(max_workers=5) as pool:
        futures = [pool.submit(worker, index) for index in range(5)]
        result = [future.result(timeout=20) for future in futures]
    assert (
        len(set(result))
        == FollowUp.objects.count()
        == models.NotificationFollowUp.objects.count()
        == 1
    )


def test_queue_failure_rolls_back_outcome_and_recovery_never_reposts(dispatch_source, monkeypatch):
    source, adapter = dispatch_source
    calls = []

    def rejected(**kwargs):
        calls.append(kwargs["request_key"])
        raise ProviderRejected()

    monkeypatch.setattr(adapter, "send_template", rejected)
    with (
        patch(
            "apps.messaging.tasks.create_notification_follow_up",
        ),
        pytest.raises(RuntimeError),
    ):
        from apps.messaging.tasks import create_notification_follow_up

        create_notification_follow_up.enqueue.side_effect = RuntimeError("fictional queue failure")
        services.dispatch_notification(job=source[0])
    assert not models.NotificationFollowUp.objects.exists()
    source[0].refresh_from_db()
    assert source[0].state == "SENDING" and models.Message.objects.get().state == "FAILED"
    assert services.dispatch_notification(job=source[0]).state == "FAILED"
    assert ensure(source).task_id and len(calls) == 1


def test_ambiguous_conversations_use_requester_instead_of_random_owner(dispatch_source, settings):
    source, _ = dispatch_source
    job, identity, conversation, appointment, account = source
    second = models.ChannelIdentity.objects.create(
        channel_account=account,
        external_identity_id="fictional-second-recipient",
        contact=appointment.contact,
        link_state="LINKED",
    )
    models.Conversation.objects.create(
        channel_identity=second, assigned_to=conversation.assigned_to
    )
    assert services.dispatch_notification(job=job).state == "FAILED"
    assert ensure(source).task.owner_id == job.requested_by_id


def test_late_delivery_does_not_remove_existing_staff_work(dispatch_source, monkeypatch):
    source, _ = fail(dispatch_source, monkeypatch)
    task = ensure(source).task
    message = models.Message.objects.get()
    message.state = "DELIVERED"
    message.save()
    result = services.reconcile_notification_outcome(job_id=source[0].id, now=timezone.now())
    assert result.state == "SENT" and ensure(source).task_id == task.id
    assert FollowUp.objects.get(pk=task.id).state == "OPEN"


@pytest.mark.parametrize("refusal", ["owner", "contact"])
def test_refused_recovery_remembers_earlier_start_after_later_reschedule(
    dispatch_source, monkeypatch, refusal
):
    source, _ = fail(dispatch_source, monkeypatch)
    appointment = source[3]
    early = timezone.now() + timedelta(minutes=15)
    appointment.starts_at, appointment.ends_at = early, early + timedelta(minutes=30)
    appointment.save()
    if refusal == "owner":
        User.objects.update(is_active=False)
    else:
        appointment.contact.archived_at = timezone.now()
        appointment.contact.save()
    refused = ensure(source)
    assert refused.task_id is None and refused.due_at == early
    appointment.starts_at = timezone.now() + timedelta(hours=3)
    appointment.ends_at = appointment.starts_at + timedelta(minutes=30)
    appointment.save()
    if refusal == "owner":
        User.objects.update(is_active=True)
    else:
        appointment.contact.archived_at = None
        appointment.contact.save()
    assert ensure(source).task.due_at == early


def test_bad_message_binding_retains_explicit_identity_owner_among_two_conversations(
    dispatch_source, monkeypatch
):
    source, _ = fail(dispatch_source, monkeypatch)
    job, identity, conversation, appointment, account = source
    message = models.Message.objects.get()
    message.client_request_key = uuid4()
    message.save()
    second = models.ChannelIdentity.objects.create(
        channel_account=account,
        external_identity_id="fictional-second-explicit-destination",
        contact=appointment.contact,
        link_state="LINKED",
    )
    models.Conversation.objects.create(channel_identity=second)
    assert ensure(source).task.owner_id == conversation.assigned_to_id
    job.refresh_from_db()
    assert job.channel_identity_id == identity.id


@pytest.mark.django_db(transaction=True)
def test_old_manual_follow_up_worker_and_new_dispatch_complete_without_deadlock(
    dispatch_source, monkeypatch, staff
):
    source, adapter = dispatch_source
    real_send = adapter.send_template
    source, _ = fail(dispatch_source, monkeypatch)
    monkeypatch.setattr(adapter, "send_template", real_send)
    old_job, _, conversation, appointment, _ = source
    message = models.Message.objects.get()
    due = models.NotificationFollowUp.objects.get(job=old_job).due_at
    appointment.version += 1
    appointment.save()
    next_job = NotificationJob.objects.create(
        appointment=appointment,
        appointment_version=appointment.version,
        kind="CONFIRMATION",
        due_at=timezone.now(),
        requested_by=staff,
    )
    manual_contact, manual_identity, resume_manual = Event(), Event(), Event()
    dispatch_started, worker_contact_attempt, worker_contact_acquired = Event(), Event(), Event()

    def run(role):
        close_old_connections()
        try:
            with connection.cursor() as cursor:
                cursor.execute("SET lock_timeout = '5s'")

            def observe(execute, sql, params, many, context):
                locking = "FOR UPDATE" in sql or "FOR NO KEY UPDATE" in sql
                contact_lock = locking and 'FROM "contacts_contact"' in sql
                app_lock = locking and 'FROM "scheduling_appointment"' in sql
                if role == "dispatch" and contact_lock:
                    dispatch_started.set()
                if role == "worker" and contact_lock:
                    worker_contact_attempt.set()
                result = execute(sql, params, many, context)
                if role == "manual" and contact_lock:
                    manual_contact.set()
                if role == "dispatch" and app_lock:
                    dispatch_started.set()
                if role == "worker" and contact_lock:
                    worker_contact_acquired.set()
                if role == "manual" and locking and 'FROM "messaging_channelidentity"' in sql:
                    manual_identity.set()
                    assert resume_manual.wait(timeout=10)
                return result

            with connection.execute_wrapper(observe):
                if role == "manual":
                    return services.create_message_follow_up(
                        message=message, owner=conversation.assigned_to, due_at=due, actor=staff
                    ).id
                if role == "dispatch":
                    return services.dispatch_notification(job=next_job).state
                return ensure(source).task_id
        finally:
            connection.close()

    with ThreadPoolExecutor(max_workers=3) as pool:
        try:
            manual = pool.submit(run, "manual")
            assert manual_identity.wait(timeout=10)
            dispatch = pool.submit(run, "dispatch")
            assert dispatch_started.wait(timeout=10)
            worker = pool.submit(run, "worker")
            assert worker_contact_attempt.wait(timeout=10)
            if not manual_contact.is_set():
                assert worker_contact_acquired.wait(timeout=10)
        finally:
            resume_manual.set()
        assert manual.result(timeout=15) == worker.result(timeout=15)
        assert dispatch.result(timeout=15) == "SENT"
    assert FollowUp.objects.count() == 1 and len(adapter.outbox) == 1


@pytest.mark.django_db(transaction=True)
def test_requester_link_and_recovery_contact_upgrade_do_not_deadlock(
    dispatch_source, monkeypatch, staff
):
    source, _ = fail(dispatch_source, monkeypatch)
    _, identity, _, appointment, _ = source
    services.unlink_identity(identity=identity, expected_version=identity.version, actor=staff)
    identity.refresh_from_db()
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT conname FROM pg_constraint "
            "WHERE conrelid = 'messaging_channelidentity'::regclass "
            "AND confrelid = 'contacts_contact'::regclass AND contype = 'f'"
        )
        contact_fk = cursor.fetchone()[0]
    routing, contact_checked, owner_locked = Event(), Event(), Event()

    def worker():
        close_old_connections()
        observed = False
        try:
            with connection.cursor() as cursor:
                cursor.execute("SET lock_timeout = '5s'")

            def observe(execute, sql, params, many, context):
                nonlocal observed
                first_owner_lock = (
                    not observed
                    and 'FROM "accounts_user"' in sql
                    and ("FOR UPDATE" in sql or "FOR NO KEY UPDATE" in sql)
                )
                if first_owner_lock:
                    observed = True
                    routing.set()
                    assert contact_checked.wait(timeout=10)
                result = execute(sql, params, many, context)
                if first_owner_lock:
                    owner_locked.set()
                return result

            with connection.execute_wrapper(observe):
                return ensure(source).task_id
        finally:
            connection.close()

    def link():
        close_old_connections()
        try:
            assert routing.wait(timeout=10)
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute("SET lock_timeout = '5s'")
                services.link_identity(
                    identity=identity,
                    contact_id=appointment.contact_id,
                    expected_version=identity.version,
                    actor=staff,
                )
                with connection.cursor() as cursor:
                    cursor.execute(
                        postgres_sql.SQL("SET CONSTRAINTS {} IMMEDIATE").format(
                            postgres_sql.Identifier(contact_fk)
                        )
                    )
                contact_checked.set()
                assert owner_locked.wait(timeout=10)
            return True
        finally:
            connection.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        recovering, linking = pool.submit(worker), pool.submit(link)
        assert recovering.result(timeout=15)
        assert linking.result(timeout=15)
    assert FollowUp.objects.get().owner_id == staff.id
    identity.refresh_from_db()
    assert identity.contact_id == appointment.contact_id and identity.link_state == "LINKED"
