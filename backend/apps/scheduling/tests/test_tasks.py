import uuid
from datetime import UTC, datetime, timedelta

import pytest
from django.contrib.auth import get_user_model

from apps.contacts.models import Contact
from apps.scheduling import services
from apps.scheduling.models import Appointment, Calendar, NotificationJob
from apps.scheduling.selectors import due_notifications
from apps.scheduling.tasks import dispatch_due_notifications

pytestmark = pytest.mark.django_db
NOW = datetime(2026, 9, 24, 9, 0, tzinfo=UTC)  # R-TIME reference date


@pytest.fixture
def appointment():
    return Appointment.objects.create(
        calendar=Calendar.objects.create(google_calendar_id="c", label="Clínica"),
        contact=Contact.objects.create(display_name="Rita Teste", source="MANUAL"),
        created_by=get_user_model().objects.create_user(username="rececao"),
        starts_at=NOW + timedelta(days=2),
        ends_at=NOW + timedelta(days=2, minutes=30),
        client_request_key=uuid.uuid4(),
    )


def job(appointment, kind, due_in, state="SCHEDULED"):
    return NotificationJob.objects.create(
        appointment=appointment, appointment_version=1, kind=kind, due_at=NOW + due_in, state=state
    )


def test_due_notifications_are_scheduled_and_not_in_the_future(appointment):
    due = job(appointment, "CONFIRMATION", timedelta(0))
    job(appointment, "REMINDER_48H", timedelta(minutes=1))
    job(appointment, "REMINDER_24H", -timedelta(hours=1), state="SENT")

    assert list(due_notifications(now=NOW)) == [due]


def test_dispatching_sends_each_due_job(appointment, monkeypatch):
    due = job(appointment, "CONFIRMATION", -timedelta(minutes=5))
    sent = []
    monkeypatch.setattr(services, "dispatch_notification", lambda *, job: sent.append(job))

    assert services.dispatch_due_notifications(now=NOW) == 1
    assert sent == [due]


def test_the_task_only_delegates(monkeypatch):
    calls = []
    monkeypatch.setattr(
        services, "dispatch_due_notifications", lambda *, now: calls.append(now) or 0
    )

    dispatch_due_notifications.call()

    assert len(calls) == 1


def test_syncing_runs_for_each_active_calendar(monkeypatch):
    active = Calendar.objects.create(google_calendar_id="a", label="A")
    Calendar.objects.create(google_calendar_id="b", label="B", is_active=False)
    synced = []
    monkeypatch.setattr(
        services, "sync_calendar", lambda *, calendar_id: synced.append(calendar_id)
    )

    assert services.sync_active_calendars() == 1
    assert synced == [active.id]
