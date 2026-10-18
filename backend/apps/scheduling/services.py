"""Agenda writes (RF-09–RF-11, RF-13, R-PROVIDER-WRITES, R-ATTENDANCE, RNF-04).

Booking flow: save the appointment PENDING with its client_request_key, call the calendar
provider through apps.integrations.providers, then mark it SYNCED. The UI shows success only
after SYNCED. A retry with the same key returns the existing appointment.
"""

import uuid
from datetime import datetime
from uuid import UUID

from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone

from apps.accounts.models import User
from apps.contacts.models import Contact
from apps.core.errors import ConflictError, DomainError
from apps.core.models import AuditEvent
from apps.core.services import record_audit
from apps.integrations import providers
from apps.integrations.calendar import EventDraft
from apps.integrations.errors import ProviderConflict, ProviderError
from apps.journey.models import ClinicService, JourneyCard, JourneyStage, StageHistory

from . import selectors
from .models import Appointment, AppointmentHistory, Calendar, NotificationJob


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
    failure = None
    with transaction.atomic():
        previous = Appointment.objects.filter(client_request_key=client_request_key).first()
        identity = dict(
            contact_id=contact_id,
            calendar_id=calendar_id,
            service_id=service_id,
            created_by_id=actor.id,
            starts_at=starts_at,
            ends_at=ends_at,
        )
        if previous and any(getattr(previous, key) != value for key, value in identity.items()):
            raise ConflictError("Esta chave de marcação já foi usada com outros dados.")
        calendar = get_object_or_404(
            Calendar.objects.select_for_update(), id=calendar_id, is_active=True
        )
        contact = get_object_or_404(
            Contact.objects.select_for_update(),
            id=contact_id,
            archived_at__isnull=True,
            anonymized_at__isnull=True,
            merged_into__isnull=True,
        )
        service = (
            get_object_or_404(ClinicService, id=service_id, is_active=True) if service_id else None
        )
        values = dict(
            calendar=calendar,
            contact=contact,
            service=service,
            created_by=actor,
            starts_at=starts_at,
            ends_at=ends_at,
        )
        appointment = (
            Appointment.objects.select_for_update()
            .filter(client_request_key=client_request_key)
            .first()
        )
        if appointment is None:
            _available(calendar, starts_at, ends_at)
            card = JourneyCard.objects.select_for_update().filter(contact=contact).first()
            first = (
                card is not None
                and card.stage in {"NOVO_CONTACTO", "PENDENCIA", "ACOMPANHAMENTO"}
                and not Appointment.objects.filter(contact=contact)
                .exclude(state="CANCELLED")
                .filter(is_first_consultation=True)
                .exists()
                and not Appointment.objects.filter(
                    contact=contact, state__in=["ATTENDED", "NO_SHOW"]
                ).exists()
            )
            try:
                with transaction.atomic():
                    appointment = Appointment.objects.create(
                        **values, is_first_consultation=first, client_request_key=client_request_key
                    )
            except IntegrityError:
                appointment = (
                    Appointment.objects.select_for_update()
                    .filter(client_request_key=client_request_key)
                    .first()
                )
                if appointment is None:
                    raise
        if any(getattr(appointment, field) != value for field, value in values.items()):
            raise ConflictError("Esta chave de marcação já foi usada com outros dados.")

    # The PENDING reservation is durable before any external side effect. A crash during
    # provider/finalization can now be recovered with this same immutable request key.
    with transaction.atomic():
        Calendar.objects.select_for_update().get(id=calendar_id)
        Contact.objects.select_for_update().get(id=contact_id)
        appointment = Appointment.objects.select_for_update().get(id=appointment.id)
        if appointment.sync_state == "SYNCED":
            return appointment
        try:
            provider = providers.calendar()
            event = provider.find_event(
                calendar_id=calendar.google_calendar_id, request_key=client_request_key
            )
            if event is None:
                _available(calendar, starts_at, ends_at, exclude=appointment)
                event = provider.create_event(
                    calendar_id=calendar.google_calendar_id,
                    request_key=client_request_key,
                    draft=_draft(appointment),
                )
            if event.cancelled or event.starts_at != starts_at or event.ends_at != ends_at:
                raise ProviderConflict()
        except ProviderError as error:
            appointment.sync_state, appointment.sync_error = "FAILED", error.code
            appointment.save(update_fields=["sync_state", "sync_error", "updated_at"])
            failure = error
        else:
            appointment.google_event_id, appointment.google_etag = event.event_id, event.etag
            appointment.sync_state, appointment.sync_error = "SYNCED", None
            appointment.last_synced_at = timezone.now()
            appointment.save()
            _history(appointment, "CREATED", actor)
            record_audit(actor=actor, action=AuditEvent.Action.CREATE, entity=appointment)
            # Booking is an explicit staff action; attendance remains its own transition.
            if appointment.is_first_consultation:
                card = JourneyCard.objects.select_for_update().filter(contact=contact).first()
                if card and card.stage in {"NOVO_CONTACTO", "PENDENCIA", "ACOMPANHAMENTO"}:
                    previous = card.stage
                    card.stage, card.stage_entered_at = (
                        JourneyStage.PRIMEIRA_CONSULTA_MARCADA,
                        timezone.now(),
                    )
                    card.version += 1
                    card.save()
                    StageHistory.objects.create(
                        card=card,
                        card_version=card.version,
                        from_stage=previous,
                        to_stage=card.stage,
                        source="MANUAL",
                        appointment=appointment,
                        actor=actor,
                        reason="Marcação da primeira consulta.",
                    )
    if failure:
        raise _provider_failure(failure)
    return appointment


def _draft(appointment):
    return EventDraft(
        title=appointment.service.label if appointment.service_id else "Consulta",
        starts_at=appointment.starts_at,
        ends_at=appointment.ends_at,
        time_zone=appointment.time_zone,
    )


def _available(calendar, start, end, exclude=None):
    if end <= start or start < timezone.now():
        raise DomainError("Escolha um horário futuro com fim depois do início.")
    busy = Appointment.objects.filter(
        calendar=calendar, starts_at__lt=end, ends_at__gt=start
    ).exclude(state="CANCELLED")
    if exclude:
        busy = busy.exclude(id=exclude.id)
    if busy.exists():
        raise ConflictError("Este horário já tem uma consulta. Escolha outro horário.")
    try:
        events = providers.calendar().list_events(
            calendar_id=calendar.google_calendar_id, start=start, end=end
        )
    except ProviderError as error:
        raise _provider_failure(error) from error
    if any(event.event_id != getattr(exclude, "google_event_id", None) for event in events):
        raise ConflictError("Este horário está ocupado no calendário. Escolha outro horário.")


def _provider_failure(error):
    return DomainError(
        {
            "code": error.code,
            "message": "Não foi possível confirmar no calendário. Atualize e tente novamente.",
        }
    )


def _history(appointment, event_type, actor=None, reason=""):
    AppointmentHistory.objects.create(
        appointment=appointment,
        appointment_version=appointment.version,
        event_type=event_type,
        starts_at=appointment.starts_at,
        ends_at=appointment.ends_at,
        state=appointment.state,
        actor=actor,
        reason=reason,
    )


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
