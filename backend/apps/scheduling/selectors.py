from datetime import datetime
from uuid import UUID

from django.conf import settings
from django.db.models import Q, QuerySet
from django.shortcuts import get_object_or_404

from apps.accounts.models import GoogleCalendarSelection
from apps.contacts.models import Contact
from apps.contacts.selectors import private_contact_fields
from apps.core.errors import DomainError
from apps.integrations import providers
from apps.integrations.calendar import event_request_key
from apps.integrations.errors import ProviderError, ProviderNotFound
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
        .defer(*private_contact_fields(path="contact"))
        .filter(starts_at__lt=end, ends_at__gt=start)
        .filter(Q(calendar__is_active=True) | Q(personal_connection__user=user))
    )
    if calendar_ids is not None:
        records = records.filter(
            Q(calendar_id__in=calendar_ids) | Q(personal_connection__user=user)
        )
    return records.order_by("starts_at", "id")


def reconciliation_inventory(*, start: datetime, end: datetime) -> dict:
    """Read the clinic union without treating an unreadable calendar as an empty one."""
    calendars = list(Calendar.objects.all().order_by("label", "id"))
    appointments = list(
        Appointment.objects.select_related("calendar", "contact", "service")
        .defer(*private_contact_fields(path="contact"))
        .filter(calendar__isnull=False, starts_at__lt=end, ends_at__gt=start)
        .order_by("starts_at", "id")
    )
    by_calendar: dict = {}
    for appointment in appointments:
        by_calendar.setdefault(appointment.calendar_id, []).append(appointment)

    items = []
    unavailable = []
    for calendar in calendars:
        rows = by_calendar.get(calendar.id, [])
        events = {}
        readable = calendar.is_active
        if readable:
            try:
                events = {
                    event.event_id: event
                    for event in providers.calendar().list_events(
                        calendar_id=calendar.google_calendar_id, start=start, end=end
                    )
                }
            except ProviderError:
                readable = False
                unavailable.append(calendar.id)

        if readable and events:
            known_ids = {row.id for row in rows}
            linked_rows = (
                Appointment.objects.select_related("calendar", "contact", "service")
                .defer(*private_contact_fields(path="contact"))
                .filter(calendar=calendar, google_event_id__in=events)
            )
            rows.extend(row for row in linked_rows if row.id not in known_ids)

        linked_ids = {row.google_event_id for row in rows if row.google_event_id}
        linked_ids |= _claimed_event_ids(events)
        linked_ids.update(_linked_personal_event_ids(calendar.google_calendar_id, events.values()))
        for row in rows:
            event = events.get(row.google_event_id)
            event_unverified = False
            if readable and row.google_event_id and event is None:
                try:
                    event = providers.calendar().get_event(
                        calendar_id=calendar.google_calendar_id,
                        event_id=row.google_event_id,
                    )
                except ProviderNotFound:
                    pass
                except ProviderError:
                    event_unverified = True
                    if calendar.id not in unavailable:
                        unavailable.append(calendar.id)

            if not calendar.is_active:
                status = "CANCELLED" if row.state == "CANCELLED" else "BACKEND_ONLY"
            elif not readable or event_unverified:
                status = "UNVERIFIED"
            elif row.state == "CANCELLED":
                status = "CANCELLED_IN_BACKEND" if event and not event.cancelled else "CANCELLED"
            elif not row.google_event_id or event is None:
                status = "BACKEND_ONLY"
            else:
                status = _linked_event_status(row, event)
            visible_google_event = events.get(row.google_event_id)
            row_outside_range = row.starts_at >= end or row.ends_at <= start
            display_event = (
                visible_google_event
                if row_outside_range and visible_google_event and not visible_google_event.cancelled
                else None
            )
            items.append(
                {
                    "appointment_id": row.id,
                    "appointment_version": row.version,
                    "calendar": calendar.id,
                    "calendar_name": calendar.label,
                    "calendar_active": calendar.is_active,
                    "google_event_id": row.google_event_id,
                    "google_etag": event.etag if event else row.google_etag,
                    "pending_export_target": (
                        row.pending_change.get("target_calendar")
                        if row.pending_change and row.pending_change.get("action") == "EXPORT"
                        else None
                    ),
                    "appointment_state": row.state,
                    "sync_state": row.sync_state,
                    "contact_name": row.contact.display_name,
                    "title": row.service.label if row.service_id else "Consulta",
                    "starts_at": display_event.starts_at if display_event else row.starts_at,
                    "ends_at": display_event.ends_at if display_event else row.ends_at,
                    "status": status,
                }
            )

        if readable:
            items.extend(
                {
                    "appointment_id": None,
                    "appointment_version": None,
                    "calendar": calendar.id,
                    "calendar_name": calendar.label,
                    "calendar_active": True,
                    "google_event_id": event.event_id,
                    "google_etag": event.etag,
                    "pending_export_target": None,
                    "appointment_state": None,
                    "sync_state": None,
                    "contact_name": None,
                    "title": event.title,
                    "starts_at": event.starts_at,
                    "ends_at": event.ends_at,
                    "status": "GOOGLE_ONLY",
                }
                for event in events.values()
                if not event.cancelled and event.event_id not in linked_ids
            )
    items.sort(key=lambda item: (item["starts_at"], str(item["appointment_id"] or "")))
    return {"items": items, "unavailable_calendars": unavailable}


def personal_reconciliation_inventory(*, start: datetime, end: datetime, user) -> dict:
    """Offer only this staff member's unlinked events from selected calendars."""
    selections = GoogleCalendarSelection.objects.select_related("connection").filter(
        connection__user=user
    )
    items, unavailable = [], []
    reconnect_required = False
    reconnect_version = None
    for selection in selections:
        if selection.connection.state == "RECONNECT_REQUIRED":
            unavailable.append(selection.id)
            reconnect_required = True
            continue
        try:
            events = providers.calendar_for_connection(selection.connection).list_events(
                calendar_id=selection.google_calendar_id, start=start, end=end
            )
        except CalendarAuthorizationRequired:
            unavailable.append(selection.id)
            reconnect_required = True
            reconnect_version = selection.connection.grant_version
            continue
        except ProviderError:
            unavailable.append(selection.id)
            continue
        linked_ids = _linked_personal_event_ids(selection.google_calendar_id, events)
        linked_ids.update(
            Appointment.objects.filter(
                calendar__google_calendar_id=selection.google_calendar_id,
                google_event_id__in=[event.event_id for event in events],
            ).values_list("google_event_id", flat=True)
        )
        items.extend(
            {
                "calendar": selection.id,
                "calendar_name": selection.label,
                "google_event_id": event.event_id,
                "google_etag": event.etag,
                "title": event.title,
                "starts_at": event.starts_at,
                "ends_at": event.ends_at,
                "status": "GOOGLE_ONLY",
            }
            for event in events
            if not event.cancelled and event.event_id not in linked_ids
        )
    items.sort(key=lambda item: (item["starts_at"], str(item["calendar"]), item["google_event_id"]))
    return {
        "items": items,
        "unavailable_calendars": unavailable,
        "reconnect_required": reconnect_required,
        "_reconnect_version": reconnect_version,
    }


def _linked_event_status(row: Appointment, event) -> str:
    if event.cancelled:
        return "CANCELLED_IN_GOOGLE"
    if event.starts_at != row.starts_at or event.ends_at != row.ends_at:
        return "MOVED_IN_GOOGLE"
    return "MATCHED"


def _visible_to(user) -> Q:
    """Clinic appointments are everyone's; one in a personal Google calendar is only its owner's."""
    return Q(calendar__isnull=False) | Q(personal_connection__user=user)


def contact_appointments(*, contact_id: UUID, user) -> QuerySet[Appointment]:
    """One contact's appointments that this staff member may see, earliest first."""
    return (
        Appointment.objects.filter(_visible_to(user), contact_id=contact_id)
        .select_related("contact__journey_card", "calendar", "service", "created_by")
        .defer(*private_contact_fields(path="contact"))
        .order_by("starts_at", "id")
    )


def due_notifications(*, now: datetime) -> QuerySet[NotificationJob]:
    """Scheduled jobs whose time has come, oldest first."""
    return NotificationJob.objects.filter(state="SCHEDULED", due_at__lte=now).order_by("due_at")


def active_calendars() -> QuerySet[Calendar]:
    return Calendar.objects.filter(is_active=True).order_by("label")


def get_appointment(*, appointment_id: UUID, user) -> Appointment:
    return get_object_or_404(Appointment.objects.filter(_visible_to(user)), id=appointment_id)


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
    } | _claimed_event_ids(event.event_id for event in events)


def _claimed_event_ids(event_ids) -> set[str]:
    """Events the app published for a stored booking or export, even before its provider
    response was saved, belong to that appointment and are never offered elsewhere."""
    keys = {key: event_id for event_id in event_ids if (key := event_request_key(event_id))}
    claimed = Appointment.objects.filter(client_request_key__in=keys).values_list(
        "client_request_key", flat=True
    )
    return {keys[key] for key in claimed}
