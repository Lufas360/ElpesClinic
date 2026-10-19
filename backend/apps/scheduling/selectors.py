from datetime import datetime
from uuid import UUID

from django.conf import settings
from django.db.models import QuerySet
from django.shortcuts import get_object_or_404

from apps.contacts.models import Contact
from apps.core.errors import DomainError
from apps.integrations import providers
from apps.integrations.errors import ProviderError
from apps.journey.models import ClinicService

from .models import Appointment, Calendar, NotificationJob


def agenda(
    *, start: datetime, end: datetime, calendar_ids: list[UUID] | None = None
) -> QuerySet[Appointment]:
    """Appointments overlapping [start, end) for the Agenda screen (RF-08). Google-only events
    are read live from the provider by the view, not stored (DEC-01)."""
    records = Appointment.objects.select_related(
        "contact", "contact__journey_card", "calendar", "service", "created_by"
    ).filter(starts_at__lt=end, ends_at__gt=start, calendar__is_active=True)
    if calendar_ids is not None:
        records = records.filter(calendar_id__in=calendar_ids)
    return records.order_by("starts_at", "id")


def contact_appointments(*, contact_id: UUID) -> QuerySet[Appointment]:
    return Appointment.objects.filter(contact_id=contact_id).order_by("starts_at", "id")


def due_notifications(*, now: datetime) -> QuerySet[NotificationJob]:
    """Scheduled jobs whose time has come, oldest first."""
    return NotificationJob.objects.filter(state="SCHEDULED", due_at__lte=now).order_by("due_at")


def active_calendars() -> QuerySet[Calendar]:
    return Calendar.objects.filter(is_active=True).order_by("label")


def get_appointment(*, appointment_id: UUID) -> Appointment:
    return get_object_or_404(Appointment, id=appointment_id)


def agenda_options() -> dict:
    return {
        "calendars": active_calendars(),
        "contacts": Contact.objects.filter(
            archived_at__isnull=True, anonymized_at__isnull=True, merged_into__isnull=True
        ).order_by("display_name", "id"),
        "services": ClinicService.objects.filter(is_active=True).order_by("label", "id"),
        "integrations": settings.INTEGRATIONS,
        "connection_state": "DEMO"
        if settings.INTEGRATIONS == "fake"
        else (
            "CONFIGURED"
            if all(
                (
                    settings.GOOGLE_CLIENT_ID,
                    settings.GOOGLE_CLIENT_SECRET,
                    settings.GOOGLE_REFRESH_TOKEN,
                )
            )
            else "DISCONNECTED"
        ),
    }


def external_events(*, start: datetime, end: datetime) -> list[dict]:
    result = []
    for calendar in active_calendars():
        linked = set(
            Appointment.objects.filter(calendar=calendar).values_list("google_event_id", flat=True)
        )
        try:
            events = providers.calendar().list_events(
                calendar_id=calendar.google_calendar_id, start=start, end=end
            )
        except ProviderError as error:
            raise DomainError(
                {
                    "code": error.code,
                    "message": "Não foi possível ler o calendário. Tente atualizar.",
                }
            ) from error
        result.extend(
            {
                "id": event.event_id,
                "calendar": calendar.id,
                "title": event.title,
                "starts_at": event.starts_at,
                "ends_at": event.ends_at,
            }
            for event in events
            if event.event_id not in linked and not event.cancelled
        )
    return result
