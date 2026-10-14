"""Agenda writes (RF-09–RF-11, RF-13, R-PROVIDER-WRITES, R-ATTENDANCE, RNF-04).

Booking flow: save the appointment PENDING with its client_request_key, call the calendar
provider through apps.integrations.providers, then mark it SYNCED. The UI shows success only
after SYNCED. A retry with the same key returns the existing appointment.
"""

import uuid
from datetime import datetime
from uuid import UUID

from apps.accounts.models import User

from . import selectors
from .models import Appointment, NotificationJob


def book_appointment(
    *,
    contact_id: UUID,
    calendar_id: UUID,
    starts_at: datetime,
    ends_at: datetime,
    service_id: UUID | None = None,
    client_request_key: uuid.UUID,
    actor: User,
) -> Appointment:
    """Create, sync to Google, mark the first consultation (data-model.md Q1) and move the card
    to PRIMEIRA_CONSULTA_MARCADA when it is one. Schedules the confirmation (RF-13)."""
    raise NotImplementedError("TEE-56")


def reschedule_appointment(
    *,
    appointment: Appointment,
    starts_at: datetime,
    ends_at: datetime,
    expected_version: int,
    actor: User,
) -> Appointment:
    """Compare-and-swap; updates Google with the etag; supersedes scheduled jobs (RNF-04)."""
    raise NotImplementedError("TEE-56")


def cancel_appointment(
    *, appointment: Appointment, expected_version: int, actor: User, reason: str = ""
) -> Appointment:
    """Cancel in Google (with the etag) and here; supersedes scheduled jobs (RNF-04)."""
    raise NotImplementedError("TEE-56")


def record_attendance(
    *,
    appointment: Appointment,
    attended: bool,
    expected_version: int,
    actor: User,
) -> Appointment:
    """Staff mark ATTENDED or NO_SHOW (never from RSVP). Calls journey.apply_attendance."""
    raise NotImplementedError("TEE-56")


def expire_past_appointments(*, now: datetime) -> int:
    """CONFIRMED appointments past their end with no attendance become EXPIRED."""
    raise NotImplementedError("TEE-56")


def sync_calendar(*, calendar_id: UUID) -> int:
    """Pull Google changes with the sync token; record UPDATED_FROM_GOOGLE history."""
    raise NotImplementedError("TEE-56")


def dispatch_notification(*, job: NotificationJob) -> NotificationJob:
    """Lock the job; send only if the appointment version still matches and it is CONFIRMED,
    otherwise SUPERSEDED (RNF-04). Reminder kinds stay off until DEC-02."""
    raise NotImplementedError("TEE-57")


def dispatch_due_notifications(*, now: datetime) -> int:
    """Dispatch every SCHEDULED job due by `now`, one by one (RNF-04)."""
    due = list(selectors.due_notifications(now=now))
    for job in due:
        dispatch_notification(job=job)
    return len(due)


def sync_active_calendars() -> int:
    """Run sync_calendar for every active calendar; returns how many were synced."""
    calendars = list(selectors.active_calendars())
    for calendar in calendars:
        sync_calendar(calendar_id=calendar.id)
    return len(calendars)
