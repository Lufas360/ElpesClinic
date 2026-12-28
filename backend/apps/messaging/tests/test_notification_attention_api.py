"""Staff attention is a database projection; recovering a task never resends."""

from datetime import timedelta
from uuid import uuid4

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.accounts.models import GoogleCalendarConnection, User
from apps.contacts.models import ANONYMIZED_NAME, Contact
from apps.contacts.tests.private import citizen_card_unread
from apps.core.models import AuditEvent
from apps.integrations import providers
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
URL = "/api/v1/messaging/attention"


def recheck(client, job, **body):
    return client.post(
        f"/api/v1/notification-jobs/{job.id}/follow-up", body, content_type="application/json"
    )


@pytest.fixture
def failed_source(dispatch_source, monkeypatch):
    source, adapter = dispatch_source

    def rejected(**kwargs):
        raise ProviderRejected()

    monkeypatch.setattr(adapter, "send_template", rejected)
    assert services.dispatch_notification(job=source[0]).state == "FAILED"
    monkeypatch.setattr(
        providers, "messaging", lambda *a, **k: pytest.fail("Attention must never call Meta")
    )
    return source


def test_shared_pending_failure_is_read_only_without_message_content(staff_client, failed_source):
    job, _, _, appointment, _ = failed_source
    before = (FollowUp.objects.count(), AuditEvent.objects.count())
    response = staff_client.get(URL)
    assert response.status_code == 200
    data = response.json()
    assert (data["count"], data["team_count"], data["mine_count"]) == (1, 1, 0)
    row = data["results"][0]
    assert row["id"] == str(job.id) and row["appointment"] == str(appointment.id)
    assert row["contact_name"] == appointment.contact.display_name
    assert row["state"] == "FAILED" and row["task"] is None and row["can_recheck"]
    assert row["reason"] == "FOLLOW_UP_PENDING" and not row["mine"]
    assert "body" not in row and "error_code" not in row and "phone" not in row
    assert (FollowUp.objects.count(), AuditEvent.objects.count()) == before


def test_recheck_creates_one_system_task_and_personal_scope_uses_session(
    staff_client, failed_source, staff, client
):
    job, _, conversation, _, _ = failed_source
    first, again = recheck(staff_client, job), recheck(staff_client, job)
    assert first.status_code == again.status_code == 200
    assert first.json()["task"] == again.json()["task"]
    assert not first.json()["mine"] and not first.json()["can_recheck"]
    task = FollowUp.objects.get()
    assert task.owner_id == conversation.assigned_to_id and task.created_by_id is None
    assert AuditEvent.objects.filter(
        entity_type="messaging.notificationfollowup", actor=staff
    ).exists()
    assert (
        staff_client.get(URL, {"scope": "MINE", "owner": str(task.owner_id)}).json()["count"] == 0
    )
    client.force_login(task.owner)
    page = client.get(URL, {"scope": "MINE"}).json()
    assert (page["team_count"], page["mine_count"], page["count"]) == (1, 1, 1)
    assert page["results"][0]["mine"] and page["results"][0]["owner_active"]


def test_unknown_stays_visible_without_a_task_or_recheck(
    dispatch_source, monkeypatch, staff_client
):
    source, adapter = dispatch_source

    def timeout(**kwargs):
        raise ProviderUnavailable()

    monkeypatch.setattr(adapter, "send_template", timeout)
    assert services.dispatch_notification(job=source[0]).state == "UNKNOWN"
    monkeypatch.setattr(providers, "messaging", lambda *a, **k: pytest.fail("No Meta retry"))
    row = staff_client.get(URL).json()["results"][0]
    assert row["reason"] == "UNKNOWN_OUTCOME" and row["task"] is None
    assert not row["can_recheck"]
    assert recheck(staff_client, source[0]).status_code == 400
    assert not FollowUp.objects.exists() and not models.NotificationFollowUp.objects.exists()


@pytest.mark.parametrize("state", ["DONE", "CANCELLED"])
def test_closed_tasks_clear_general_and_personal_signals(failed_source, staff_client, state):
    task = services.ensure_notification_follow_up(job_id=failed_source[0].id).task
    task.state = state
    task.completed_at = timezone.now() if state == "DONE" else None
    task.save()
    page = staff_client.get(URL).json()
    assert page["results"] == [] and page["team_count"] == page["mine_count"] == 0


def test_delivery_resolved_retains_honest_open_follow_up(failed_source, staff_client):
    job = failed_source[0]
    task = services.ensure_notification_follow_up(job_id=job.id).task
    message = models.Message.objects.get()
    message.state = "DELIVERED"
    message.save()
    services.reconcile_notification_outcome(job_id=job.id, now=timezone.now())
    row = staff_client.get(URL).json()["results"][0]
    assert row["state"] == "SENT" and row["reason"] == "DELIVERY_RESOLVED"
    assert row["task"] == str(task.id)


@pytest.mark.parametrize("state", ["anonymized", "merged", "private"])
def test_hidden_contact_and_private_booking_never_leak_counts_or_allow_recheck(
    failed_source, staff_client, state, staff
):
    appointment = failed_source[3]
    if state == "private":
        appointment.personal_connection = GoogleCalendarConnection.objects.create(
            user=staff,
            google_subject="fictional-subject",
            account_email="fictional@example.invalid",
            refresh_token="fictional-refresh",
        )
        appointment.calendar = None
        appointment.google_subject_at_booking = "fictional-subject"
        appointment.personal_google_calendar_id = "primary"
        appointment.save()
    else:
        contact = appointment.contact
        if state == "anonymized":
            contact.display_name = ANONYMIZED_NAME
            contact.phone = contact.citizen_card = None
            contact.anonymized_at = timezone.now()
        else:
            contact.merged_into = Contact.objects.create(
                display_name="Outro fictício", source="MANUAL"
            )
        contact.save()
    data = staff_client.get(URL).json()
    assert data["count"] == data["team_count"] == data["mine_count"] == 0
    assert recheck(staff_client, failed_source[0]).status_code == 404
    assert not FollowUp.objects.exists()


def test_no_owner_refusal_stays_visible_then_can_recover(failed_source, staff_client):
    job, _, conversation, appointment, _ = failed_source
    inactive = User.objects.create_user(username="fictional-inactive-owner", is_active=False)
    job.requested_by = appointment.created_by = inactive
    job.save()
    appointment.save()
    User.objects.filter(pk=conversation.assigned_to_id).update(is_active=False)
    refused = recheck(staff_client, job)
    assert refused.status_code == 200
    assert refused.json()["task"] is None and refused.json()["reason"] == "OWNER_UNAVAILABLE"
    due = models.NotificationFollowUp.objects.get(job=job).due_at
    User.objects.filter(pk=conversation.assigned_to_id).update(is_active=True)
    result = recheck(staff_client, job)
    assert result.status_code == 200 and result.json()["task"]
    assert FollowUp.objects.get().due_at == due


def test_inactive_existing_task_owner_is_general_only(failed_source, staff_client):
    task = services.ensure_notification_follow_up(job_id=failed_source[0].id).task
    User.objects.filter(pk=task.owner_id).update(is_active=False)
    data = staff_client.get(URL).json()
    assert data["team_count"] == 1 and data["mine_count"] == 0
    assert data["results"][0]["reason"] == "OWNER_UNAVAILABLE"
    assert not data["results"][0]["owner_active"]


@pytest.mark.parametrize("query", [{"scope": "OTHER"}, {"scope": "MINE; DROP TABLE"}])
def test_scope_is_validated(staff_client, query):
    assert staff_client.get(URL, query).status_code == 400


@pytest.mark.parametrize("body", [{"owner": str(uuid4())}, {"due_at": "2026-09-24T11:00:00Z"}])
def test_recheck_refuses_routing_overrides(staff_client, failed_source, body):
    assert recheck(staff_client, failed_source[0], **body).status_code == 400
    assert not FollowUp.objects.exists()


def test_stable_pagination_counts_and_unknown_error_allowlist(staff_client, failed_source):
    job = failed_source[0]
    job.error_code = "__proto__"
    job.save()
    second = NotificationJob.objects.create(
        appointment=failed_source[3],
        appointment_version=99,
        kind="CONFIRMATION",
        state="UNKNOWN",
        due_at=timezone.now() + timedelta(days=1),
    )
    first = staff_client.get(URL, {"page_size": 1}).json()
    later = staff_client.get(URL, {"page_size": 1, "page": 2}).json()
    assert first["count"] == first["team_count"] == later["team_count"] == 2
    assert first["next"] and later["previous"]
    assert {first["results"][0]["id"], later["results"][0]["id"]} == {str(job.id), str(second.id)}
    assert "__proto__" not in str(first)


@pytest.mark.parametrize(
    "path,method",
    [
        (URL, "get"),
        ("/api/v1/notification-jobs/00000000-0000-4000-8000-000000000001/follow-up", "post"),
    ],
)
def test_sign_in_required(client, path, method):
    assert getattr(client, method)(path).status_code == 401


def test_twenty_attention_rows_use_bounded_queries(staff_client, failed_source):
    for version in range(2, 21):
        NotificationJob.objects.create(
            appointment=failed_source[3],
            appointment_version=version,
            kind="CONFIRMATION",
            state="FAILED",
            due_at=timezone.now(),
        )
    with CaptureQueriesContext(connection) as queries:
        response = staff_client.get(URL)
    assert response.status_code == 200 and len(response.json()["results"]) == 20
    assert len(queries) <= 8


def test_archived_contact_refusal_is_visible_without_claiming_a_task(failed_source, staff_client):
    contact = failed_source[3].contact
    contact.archived_at = timezone.now()
    contact.save()
    response = recheck(staff_client, failed_source[0])
    assert response.status_code == 200 and response.json()["task"] is None
    assert response.json()["reason"] == "CONTACT_UNAVAILABLE"
    assert staff_client.get(URL).json()["team_count"] == 1


@pytest.mark.parametrize("state", ["SCHEDULED", "SENT", "SENDING", "CANCELLED", "SUPERSEDED"])
def test_existing_shared_job_without_failure_work_returns_400(prepared_source, staff_client, state):
    job = prepared_source[0]
    job.state = state
    job.save()
    assert recheck(staff_client, job).status_code == 400
    assert not FollowUp.objects.exists() and not models.NotificationFollowUp.objects.exists()


@pytest.mark.parametrize("state", ["DONE", "CANCELLED"])
def test_recheck_does_not_reopen_closed_task(failed_source, staff_client, state):
    task = services.ensure_notification_follow_up(job_id=failed_source[0].id).task
    task.state = state
    task.completed_at = timezone.now() if state == "DONE" else None
    task.save()
    assert recheck(staff_client, failed_source[0]).status_code == 400
    task.refresh_from_db()
    assert task.state == state and FollowUp.objects.count() == 1


def test_unknown_with_historical_owned_task_stays_team_only(failed_source, client):
    job = failed_source[0]
    task = services.ensure_notification_follow_up(job_id=job.id).task
    job.state = "UNKNOWN"
    job.save()
    client.force_login(task.owner)
    data = client.get(URL).json()
    assert data["team_count"] == 1 and data["mine_count"] == 0
    assert not data["results"][0]["mine"]
    assert data["results"][0]["reason"] == "UNKNOWN_OUTCOME"
    assert client.get(URL, {"scope": "MINE"}).json()["results"] == []


def test_neither_attention_nor_the_work_behind_it_reads_a_citizen_card(staff_client, failed_source):
    """RNF-09"""
    job, _, _, appointment, _ = failed_source
    with citizen_card_unread():
        assert staff_client.get(URL).json()["count"] == 1
        assert recheck(staff_client, job).status_code == 200
        services.dispatch_notification(job=job)
        services.queue_booking_confirmation(appointment_id=appointment.id)
        services.queue_booking_reminder(
            appointment_id=appointment.id, booked_at=appointment.created_at
        )
