from datetime import datetime
from uuid import UUID

from django.db.models import QuerySet
from django.shortcuts import get_object_or_404

from .models import Appointment, Calendar, NotificationJob


def agenda(
    *, start: datetime, end: datetime, calendar_ids: list[UUID] | None = None
) -> QuerySet[Appointment]:
    """Appointments overlapping [start, end) for the Agenda screen (RF-08). Google-only events
    are read live from the provider by the view, not stored (DEC-01)."""
    appointments = Appointment.objects.filter(starts_at__lt=end, ends_at__gt=start)
    if calendar_ids is not None:
        appointments = appointments.filter(calendar_id__in=calendar_ids)
    return appointments.select_related(
        "contact__journey_card", "calendar", "service", "created_by"
    ).order_by("starts_at", "id")


def contact_appointments(*, contact_id: UUID) -> QuerySet[Appointment]:
    raise NotImplementedError("TEE-56")


def due_notifications(*, now: datetime) -> QuerySet[NotificationJob]:
    """Scheduled jobs whose time has come, oldest first."""
    return NotificationJob.objects.filter(state="SCHEDULED", due_at__lte=now).order_by("due_at")


def active_calendars() -> QuerySet[Calendar]:
    return Calendar.objects.filter(is_active=True).order_by("label")


def get_appointment(*, appointment_id: UUID) -> Appointment:
    return get_object_or_404(Appointment, id=appointment_id)
