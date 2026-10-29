from datetime import datetime
from uuid import UUID

from django.conf import settings
from django.db.models import Q, QuerySet
from django.shortcuts import get_object_or_404

from apps.accounts.models import GoogleCalendarSelection
from apps.contacts.models import Contact
from apps.core.errors import DomainError
from apps.integrations import providers
from apps.integrations.errors import ProviderError
from apps.integrations.google_calendar import CalendarAuthorizationRequired
from apps.journey.models import ClinicService

from .models import Appointment, Calendar, NotificationJob


def agenda(
    *, start: datetime, end: datetime, user, calendar_ids: list[UUID] | None = None
) -> QuerySet[Appointment]:
    """Appointments overlapping [start, end) for the Agenda screen (RF-08). Google-only events
    are read live from the provider by the view, not stored (DEC-01)."""
    records = (
        Appointment.objects.select_related(
            "contact",
            "contact__journey_card",
            "calendar",
            "personal_connection",
            "service",
            "created_by",
        )
        .filter(starts_at__lt=end, ends_at__gt=start)
        .filter(Q(calendar__is_active=True) | Q(personal_connection__user=user))
    )
    if calendar_ids is not None:
        records = records.filter(
            Q(calendar_id__in=calendar_ids) | Q(personal_connection__user=user)
        )
    return records.order_by("starts_at", "id")


def contact_appointments(*, contact_id: UUID) -> QuerySet[Appointment]:
    return Appointment.objects.filter(contact_id=contact_id).order_by("starts_at", "id")


def due_notifications(*, now: datetime) -> QuerySet[NotificationJob]:
    """Scheduled jobs whose time has come, oldest first."""
    return NotificationJob.objects.filter(state="SCHEDULED", due_at__lte=now).order_by("due_at")


def active_calendars() -> QuerySet[Calendar]:
    return Calendar.objects.filter(is_active=True).order_by("label")


def get_appointment(*, appointment_id: UUID, user) -> Appointment:
    return get_object_or_404(
        Appointment.objects.filter(Q(calendar__isnull=False) | Q(personal_connection__user=user)),
        id=appointment_id,
    )


def agenda_options(*, user) -> dict:
    return {
        "calendars": active_calendars(),
        "personal_calendars": [
            {"id": row.id, "label": row.label}
            for row in GoogleCalendarSelection.objects.filter(
                connection__user=user, connection__state="CONNECTED"
            ).order_by("label")
        ],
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


def external_events(
    *, start: datetime, end: datetime, user
) -> tuple[list[dict], str | None, str | None, object]:
    result = []
    clinic_status = None
    personal_status = None
    personal_reconnect_version = None
    selections = list(
        GoogleCalendarSelection.objects.select_related("connection")
        .filter(connection__user=user, connection__state="CONNECTED")
        .order_by("id")
    )
    clinic_grant_missing = settings.INTEGRATIONS == "live" and not all(
        (settings.GOOGLE_CLIENT_ID, settings.GOOGLE_CLIENT_SECRET, settings.GOOGLE_REFRESH_TOKEN)
    )
    clinic_calendars = [] if selections and clinic_grant_missing else active_calendars()
    for calendar in clinic_calendars:
        linked = set(
            Appointment.objects.filter(calendar=calendar).values_list("google_event_id", flat=True)
        )
        try:
            events = providers.calendar().list_events(
                calendar_id=calendar.google_calendar_id, start=start, end=end
            )
        except ProviderError as error:
            if selections:
                clinic_status = (
                    "authorization_required"
                    if isinstance(error, CalendarAuthorizationRequired)
                    else "unavailable"
                )
                continue
            raise DomainError(
                {
                    "code": error.code,
                    "message": "Não foi possível ler o calendário. Tente atualizar.",
                }
            ) from error
        linked.update(_linked_personal_event_ids(calendar.google_calendar_id, events))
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
    clinic_calendar_ids = {
        calendar.id: calendar.google_calendar_id for calendar in clinic_calendars
    }
    seen_events = {(clinic_calendar_ids[event["calendar"]], event["id"]) for event in result}
    for selection in selections:
        linked = set(
            Appointment.objects.filter(
                calendar__google_calendar_id=selection.google_calendar_id
            ).values_list("google_event_id", flat=True)
        )
        try:
            events = providers.calendar_for_connection(selection.connection).list_events(
                calendar_id=selection.google_calendar_id, start=start, end=end
            )
        except CalendarAuthorizationRequired:
            personal_reconnect_version = selection.connection.grant_version
            break
        except ProviderError:
            personal_status = "unavailable"
            continue
        linked.update(_linked_personal_event_ids(selection.google_calendar_id, events))
        visible_events = [
            event
            for event in events
            if not event.cancelled
            and event.event_id not in linked
            and (selection.google_calendar_id, event.event_id) not in seen_events
        ]
        result.extend(
            {
                "id": event.event_id,
                "calendar": selection.id,
                "title": event.title,
                "starts_at": event.starts_at,
                "ends_at": event.ends_at,
            }
            for event in visible_events
        )
        seen_events.update(
            (selection.google_calendar_id, event.event_id) for event in visible_events
        )
    return result, clinic_status, personal_status, personal_reconnect_version


def _linked_personal_event_ids(calendar_id: str, events) -> set[str]:
    """Hide dashboard consultations from every external feed, including shared Google grants."""
    candidates = Appointment.objects.filter(
        personal_connection__isnull=False,
        google_event_id__in=[event.event_id for event in events],
    ).only("google_event_id", "personal_google_calendar_id")
    return {
        appointment.google_event_id
        for appointment in candidates
        if appointment.personal_google_calendar_id == calendar_id
    }
