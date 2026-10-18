"""Agenda writes (RF-09–RF-11, RF-13, R-PROVIDER-WRITES, R-ATTENDANCE, RNF-04).

Booking flow: save the appointment PENDING with its client_request_key, call the calendar
provider through apps.integrations.providers, then mark it SYNCED. The UI shows success only
after SYNCED. A retry with the same key returns the existing appointment.
"""

import uuid
from datetime import datetime
from uuid import UUID

from django.db import connection, transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone

from apps.accounts.models import User
from apps.contacts.models import Contact, LeadSource
from apps.contacts.services import create_contact
from apps.core.errors import ConflictError, DomainError
from apps.core.models import AuditEvent
from apps.core.services import record_audit
from apps.integrations import providers
from apps.integrations.calendar import EventDraft
from apps.integrations.errors import ProviderError
from apps.journey.models import ClinicService

from . import selectors
from .models import Appointment, AppointmentHistory, Calendar, NotificationJob


def book_appointment(
    *,
    contact_id: UUID | None = None,
    contact_name: str | None = None,
    calendar_id: UUID,
    starts_at: datetime,
    ends_at: datetime,
    service_id: UUID | None = None,
    client_request_key: uuid.UUID,
    actor: User,
) -> Appointment:
    """Persist an idempotent booking before asking the configured calendar provider.

    Named contacts are explicitly new contacts; names never identify or merge existing people.
    Journey transitions and outbound notifications remain separate feature work.
    """
    if bool(contact_id) == bool(contact_name):
        raise DomainError("Escolha um contacto ou indique um novo nome.")
    if ends_at <= starts_at:
        raise DomainError("O fim tem de ser depois do início.")
    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", [str(client_request_key)])
        existing = (
            Appointment.objects.select_related("contact")
            .filter(client_request_key=client_request_key)
            .first()
        )
        if existing:
            same_contact = (
                existing.contact_id == contact_id
                if contact_id
                else existing.contact.display_name == contact_name
            )
            if not (
                same_contact
                and existing.calendar_id == calendar_id
                and existing.service_id == service_id
                and existing.starts_at == starts_at
                and existing.ends_at == ends_at
                and existing.created_by_id == actor.id
            ):
                raise ConflictError("A chave já foi usada para outra consulta.")
            if existing.sync_state == "SYNCED":
                return existing
            event = providers.calendar().find_event_by_request_key(
                calendar_id=existing.calendar.google_calendar_id, request_key=client_request_key
            )
            if event:
                existing.google_event_id = event.event_id
                existing.google_etag = event.etag
                existing.sync_state = "SYNCED"
                existing.sync_error = None
                existing.last_synced_at = timezone.now()
                existing.save(
                    update_fields=[
                        "google_event_id",
                        "google_etag",
                        "sync_state",
                        "sync_error",
                        "last_synced_at",
                        "updated_at",
                    ]
                )
                return existing
            raise ConflictError(
                "Consulta guardada; sincronização por confirmar. Não volte a criar."
            )
        calendar = get_object_or_404(Calendar, id=calendar_id, is_active=True)
        service = (
            get_object_or_404(ClinicService, id=service_id, is_active=True) if service_id else None
        )
        contact = (
            get_object_or_404(
                Contact,
                id=contact_id,
                archived_at__isnull=True,
                anonymized_at__isnull=True,
                merged_into__isnull=True,
            )
            if contact_id
            else create_contact(display_name=contact_name, source=LeadSource.MANUAL, actor=actor)
        )
        appointment = Appointment.objects.create(
            contact=contact,
            calendar=calendar,
            service=service,
            created_by=actor,
            starts_at=starts_at,
            ends_at=ends_at,
            client_request_key=client_request_key,
        )
        AppointmentHistory.objects.create(
            appointment=appointment,
            appointment_version=appointment.version,
            event_type="CREATED",
            starts_at=starts_at,
            ends_at=ends_at,
            state=appointment.state,
            actor=actor,
        )
        record_audit(actor=actor, action=AuditEvent.Action.CREATE, entity=appointment)
    # The pending row survives timeouts and restarts. Never retry an ambiguous write blindly.
    try:
        event = providers.calendar().create_event(
            calendar_id=calendar.google_calendar_id,
            request_key=client_request_key,
            draft=EventDraft(
                title=service.label if service else "Consulta", starts_at=starts_at, ends_at=ends_at
            ),
        )
    except ProviderError as error:
        Appointment.objects.filter(id=appointment.id).update(sync_error=error.code)
        raise DomainError(
            {
                "code": error.code,
                "message": "Consulta guardada; não foi possível confirmar a sincronização.",
            }
        ) from error
    appointment.google_event_id = event.event_id
    appointment.google_etag = event.etag
    appointment.sync_state = "SYNCED"
    appointment.last_synced_at = timezone.now()
    appointment.save(
        update_fields=[
            "google_event_id",
            "google_etag",
            "sync_state",
            "last_synced_at",
            "updated_at",
        ]
    )
    return appointment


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
