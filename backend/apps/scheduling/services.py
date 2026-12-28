"""Agenda writes (RF-09–RF-11, RF-13, R-PROVIDER-WRITES, R-ATTENDANCE, RNF-04).

Booking flow: save the appointment PENDING with its client_request_key, call the calendar
provider through apps.integrations.providers, then mark it SYNCED. The UI shows success only
after SYNCED. A retry with the same key returns the existing appointment.
"""

import uuid
from contextlib import suppress
from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID

from django.db import IntegrityError, connection, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone

from apps.accounts.models import GoogleCalendarConnection, GoogleCalendarSelection, User
from apps.contacts.models import Contact
from apps.contacts.selectors import surviving_id
from apps.contacts.services import create_contact
from apps.core.crypto import blind_index
from apps.core.errors import ConflictError, DomainError
from apps.core.models import AuditEvent
from apps.core.services import record_audit
from apps.integrations import providers
from apps.integrations.calendar import CalendarEvent, EventDraft, event_request_key
from apps.integrations.errors import ProviderConflict, ProviderError, ProviderNotFound
from apps.integrations.google_calendar import CalendarAuthorizationRequired
from apps.journey.models import ClinicService, JourneyCard, JourneyStage, StageHistory

from . import selectors
from .models import Appointment, AppointmentHistory, Calendar, NotificationJob


def _queue_confirmation(appointment, actor=None, *, only_if_tracked=False):
    """The sole booking-to-Messaging boundary; work is committed with booking success."""
    from apps.messaging.services import queue_booking_confirmation, queue_booking_reminder

    confirmation = queue_booking_confirmation(
        appointment_id=appointment.id, requested_by=actor, only_if_tracked=only_if_tracked
    )
    if confirmation is not None:
        queue_booking_reminder(
            appointment_id=appointment.id, booked_at=timezone.now(), requested_by=actor
        )


def book_appointment(
    *,
    contact_id: UUID | None = None,
    contact_name: str | None = None,
    calendar_id: UUID | None,
    starts_at: datetime,
    ends_at: datetime,
    service_id: UUID | None = None,
    client_request_key: uuid.UUID,
    actor: User,
) -> Appointment:
    """Create, sync to Google and, once Google has it, mark the first consultation (data-model.md
    Q1) and move the card to PRIMEIRA_CONSULTA_MARCADA. Schedules the confirmation (RF-13)."""
    failure = None
    if bool(contact_id) == bool(contact_name):
        raise DomainError("Escolha um contacto ou indique um novo nome.")
    with transaction.atomic():
        # Ported from David's 5850eee: serialize new-name retries before creating a contact.
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", [str(client_request_key)])
        previous = Appointment.objects.filter(client_request_key=client_request_key).first()
        if previous:  # a merge needs this lock too, so the contact doesn't change from here on
            _lock_change_owner(previous)
            previous.refresh_from_db()
        if previous and bool(contact_name) != bool(previous.booking_contact_name):
            raise ConflictError("Esta chave de marcação já foi usada com outros dados.")
        if contact_name and previous:
            if previous.booking_contact_name != contact_name:
                raise ConflictError("Esta chave de marcação já foi usada com outros dados.")
            contact_id = previous.contact_id
        elif previous:  # sent again after a merge, it is still the same booking
            contact_id = surviving_id(contact_id=contact_id)
        personal_connection = None
        personal_calendar_id = None
        if previous and previous.personal_connection_id:
            personal_connection = previous.personal_connection
            personal_calendar_id = previous.personal_google_calendar_id
            if not previous.google_event_id and (
                personal_connection.state != GoogleCalendarConnection.State.CONNECTED
                or personal_connection.google_subject != previous.google_subject_at_booking
            ):
                raise DomainError(
                    "Volte a ligar a conta Google original para retomar esta marcação."
                )
        elif previous is None:
            personal_connection = (
                GoogleCalendarConnection.objects.select_for_update()
                .filter(user=actor, state=GoogleCalendarConnection.State.CONNECTED)
                .first()
            )
            if personal_connection:
                try:
                    entries = providers.calendar_for_connection(
                        personal_connection
                    ).list_calendars()
                except ProviderError as error:
                    raise _provider_failure(error) from error
                primary = next((entry for entry in entries if entry.get("primary")), None)
                if not primary or primary.get("accessRole") not in {"owner", "writer"}:
                    raise DomainError(
                        "A conta Google não permite escrever no calendário principal."
                    )
                personal_calendar_id = primary["id"]
        if personal_connection:
            calendar_id = None
        if not personal_connection and calendar_id is None:
            raise DomainError("Ligue a sua conta Google ou escolha um calendário da clínica.")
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
        calendar = (
            get_object_or_404(Calendar.objects.select_for_update(), id=calendar_id, is_active=True)
            if calendar_id
            else None
        )
        contact = (
            get_object_or_404(
                Contact.objects.select_for_update(),
                # Looked up under the calendar's lock, which a merge takes first (RF-04).
                id=surviving_id(contact_id=contact_id),
                archived_at__isnull=True,
                anonymized_at__isnull=True,
                merged_into__isnull=True,
            )
            if contact_id
            else create_contact(display_name=contact_name, source="MANUAL", actor=actor)
        )
        contact_id = contact.id
        service = (
            get_object_or_404(ClinicService, id=service_id, is_active=True) if service_id else None
        )
        values = dict(
            calendar=calendar,
            personal_connection=personal_connection,
            google_subject_at_booking=(
                previous.google_subject_at_booking
                if previous and previous.personal_connection_id
                else personal_connection.google_subject
                if personal_connection
                else None
            ),
            personal_google_calendar_id=personal_calendar_id,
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
            _available_booking(
                calendar, personal_connection, personal_calendar_id, starts_at, ends_at
            )
            try:
                with transaction.atomic():
                    appointment = Appointment.objects.create(
                        **values,
                        google_recurring_event_id="",
                        client_request_key=client_request_key,
                        booking_contact_name=contact_name,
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
        if calendar_id:
            Calendar.objects.select_for_update().get(id=calendar_id)
        else:
            GoogleCalendarConnection.objects.select_for_update().get(id=personal_connection.id)
        _lock_contact(appointment.id)
        appointment = Appointment.objects.select_for_update().get(id=appointment.id)
        if appointment.google_event_id:
            # A later change may be pending/failed. Replaying its original booking must
            # return that honest current state, not create another CREATED history row.
            _queue_confirmation(appointment, actor)
            return appointment
        try:
            provider = (
                providers.calendar_for_connection(personal_connection)
                if personal_connection
                else providers.calendar()
            )
            google_calendar_id = personal_calendar_id or calendar.google_calendar_id
            event = provider.find_event(
                calendar_id=google_calendar_id, request_key=client_request_key
            )
            if event is None:
                _available_booking(
                    calendar,
                    personal_connection,
                    personal_calendar_id,
                    starts_at,
                    ends_at,
                    exclude=appointment,
                    provider=provider,
                )
                event = provider.create_event(
                    calendar_id=google_calendar_id,
                    request_key=client_request_key,
                    draft=_draft(appointment, include_booker=True),
                )
            if event.cancelled or event.starts_at != starts_at or event.ends_at != ends_at:
                raise ProviderConflict()
            if _linked_elsewhere(google_calendar_id, event.event_id, appointment):
                raise ProviderConflict()
        except ProviderError as error:
            appointment.sync_state, appointment.sync_error = "FAILED", error.code
            appointment.save(update_fields=["sync_state", "sync_error", "updated_at"])
            failure = error
        else:
            appointment.google_event_id, appointment.google_etag = event.event_id, event.etag
            if personal_connection:
                appointment.personal_event_key = _personal_event_key(
                    personal_connection.id,
                    appointment.google_subject_at_booking,
                    personal_calendar_id,
                    event.event_id,
                )
            appointment.sync_state, appointment.sync_error = "SYNCED", None
            appointment.last_synced_at = timezone.now()
            _mark_first_consultation(appointment, actor)
            appointment.save()
            _history(appointment, "CREATED", actor)
            record_audit(actor=actor, action=AuditEvent.Action.CREATE, entity=appointment)
            _queue_confirmation(appointment, actor)
    if failure:
        raise _provider_failure(failure)
    return appointment


def _lock_contact(appointment_id) -> None:
    """Lock whoever an appointment is with now: after a merge, the contact that stayed. The caller
    holds a calendar or a Google connection, which keeps merges out."""
    contacts = Contact.objects.select_for_update(of=("self",)).only("id")
    contacts.get(appointments=appointment_id)


def _mark_first_consultation(appointment, actor) -> None:
    """Google has just taken this booking: if it is the contact's first consultation (data-model.md
    Q1), mark it and move the card. Decided now and not when it was reserved, because Google may
    refuse a reservation, and then the next booking is the first. The caller holds the contact and
    saves the appointment."""
    card = JourneyCard.objects.select_for_update().filter(contact=appointment.contact_id).first()
    if card is None or card.stage not in {
        "NOVO_CONTACTO",
        "PENDENCIA",
        "ACOMPANHAMENTO",
        "PRIMEIRA_CONSULTA_MARCADA",
    }:
        return
    others = Appointment.objects.filter(contact=appointment.contact_id).exclude(id=appointment.id)
    if others.filter(
        Q(is_first_consultation=True) & ~Q(state="CANCELLED") | Q(state__in=["ATTENDED", "NO_SHOW"])
    ).exists():
        return
    appointment.is_first_consultation = True
    # Booking is an explicit staff action; attendance remains its own transition.
    if card.stage != JourneyStage.PRIMEIRA_CONSULTA_MARCADA:
        previous = card.stage
        card.stage, card.stage_entered_at = JourneyStage.PRIMEIRA_CONSULTA_MARCADA, timezone.now()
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


def _draft(appointment, *, include_booker=False):
    description = ""
    if include_booker:
        connection = GoogleCalendarConnection.objects.filter(
            user_id=appointment.created_by_id,
            state=GoogleCalendarConnection.State.CONNECTED,
        ).first()
        if connection:
            description = f"Marcada por: {connection.account_email}"
    return EventDraft(
        title=appointment.service.label if appointment.service_id else "Consulta",
        starts_at=appointment.starts_at,
        ends_at=appointment.ends_at,
        time_zone=appointment.time_zone,
        description=description,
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


def _available_booking(
    calendar, personal_connection, personal_calendar_id, start, end, exclude=None, provider=None
):
    if calendar:
        return _available(calendar, start, end, exclude=exclude)
    if end <= start or start < timezone.now():
        raise DomainError("Escolha um horário futuro com fim depois do início.")
    busy = Appointment.objects.filter(
        personal_connection=personal_connection, starts_at__lt=end, ends_at__gt=start
    ).exclude(state="CANCELLED")
    if exclude:
        busy = busy.exclude(id=exclude.id)
    if busy.exists():
        raise ConflictError("Este horário já tem uma consulta. Escolha outro horário.")
    provider = provider or providers.calendar_for_connection(personal_connection)
    try:
        events = provider.list_events(calendar_id=personal_calendar_id, start=start, end=end)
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
    return _change(
        appointment, expected_version, actor, "RESCHEDULED", starts_at=starts_at, ends_at=ends_at
    )


def cancel_appointment(
    *, appointment: Appointment, expected_version: int, actor: User, reason: str = ""
) -> Appointment:
    """Cancel in Google (with the etag) and here; supersedes scheduled jobs (RNF-04)."""
    return _change(appointment, expected_version, actor, "CANCELLED", reason=reason)


def _replay(row, version, action, actor, start, end, reason):
    return (
        row.version == version + 1
        and row.history.filter(
            appointment_version=row.version,
            event_type=action,
            actor=actor,
            reason=reason,
            starts_at=start,
            ends_at=end,
        ).exists()
    )


def _lock_change_owner(appointment):
    if appointment.calendar_id:
        calendar = Calendar.objects.select_for_update().get(id=appointment.calendar_id)
        return calendar, None
    owner = GoogleCalendarConnection.objects.select_for_update().get(
        id=appointment.personal_connection_id
    )
    return None, owner


def _change_provider(row, calendar, owner):
    if calendar:
        return providers.calendar(), calendar.google_calendar_id
    if (
        owner.state != GoogleCalendarConnection.State.CONNECTED
        or owner.google_subject != row.google_subject_at_booking
    ):
        raise DomainError("Volte a ligar a conta Google original para alterar esta consulta.")
    return providers.calendar_for_connection(owner), row.personal_google_calendar_id


def _change(appointment, version, actor, action, *, starts_at=None, ends_at=None, reason=""):
    failure = None
    start, end = starts_at or appointment.starts_at, ends_at or appointment.ends_at
    intent = {
        "action": action,
        "version": version,
        "actor": str(actor.id),
        "start": start.astimezone(UTC).isoformat(),
        "end": end.astimezone(UTC).isoformat(),
        "reason": reason,
    }
    with transaction.atomic():
        calendar, owner = _lock_change_owner(appointment)
        row = Appointment.objects.select_for_update().get(id=appointment.id)
        if _replay(row, version, action, actor, start, end, reason):
            return row
        if row.version != version:
            raise ConflictError()
        if row.state != "CONFIRMED" or not row.google_event_id:
            raise DomainError("Esta consulta já não permite esta alteração.")
        provider, google_calendar_id = _change_provider(row, calendar, owner)
        recovering = row.pending_change is not None
        if recovering and row.pending_change != intent:
            raise ConflictError("Existe uma alteração por confirmar. Retome essa operação.")
        if not recovering:
            if action == "RESCHEDULED":
                if calendar and not calendar.is_active:
                    raise DomainError("Este calendário está inativo.")
                _available_booking(
                    calendar,
                    owner,
                    row.personal_google_calendar_id,
                    start,
                    end,
                    exclude=row,
                    provider=provider,
                )
            try:
                remote = provider.get_event(
                    calendar_id=google_calendar_id, event_id=row.google_event_id
                )
            except ProviderError as error:
                raise _provider_failure(error) from error
            if remote.etag != row.google_etag or remote.cancelled:
                raise ConflictError("O evento foi alterado no Google. Atualize a agenda.")
            row.pending_change, row.sync_state = intent, "PENDING"
            row.save(update_fields=["pending_change", "sync_state", "updated_at"])

    # Durable intent survives a process failure after Google confirms the update.
    with transaction.atomic():
        calendar, owner = _lock_change_owner(appointment)
        row = Appointment.objects.select_for_update().get(id=appointment.id)
        if _replay(row, version, action, actor, start, end, reason):
            return row
        if row.version != version or row.pending_change != intent:
            raise ConflictError()
        provider, google_calendar_id = _change_provider(row, calendar, owner)
        try:
            try:
                remote = provider.get_event(
                    calendar_id=google_calendar_id, event_id=row.google_event_id
                )
            except ProviderNotFound:
                if action != "CANCELLED":
                    raise
                remote = CalendarEvent(row.google_event_id, "missing", "", None, None, True)
            reached = (
                remote.cancelled
                if action == "CANCELLED"
                else (not remote.cancelled and remote.starts_at == start and remote.ends_at == end)
            )
            # The durable, validated intent is current under this lock. Another identical
            # request may already have completed Google during the handoff between locks.
            if not reached:
                if remote.etag != row.google_etag or remote.cancelled:
                    raise ProviderConflict()
                if action == "RESCHEDULED":
                    _available_booking(
                        calendar,
                        owner,
                        row.personal_google_calendar_id,
                        start,
                        end,
                        exclude=row,
                        provider=provider,
                    )
                    remote = provider.update_event(
                        calendar_id=google_calendar_id,
                        event_id=row.google_event_id,
                        etag=row.google_etag,
                        draft=replace(_draft(row), starts_at=start, ends_at=end),
                    )
                else:
                    remote = provider.cancel_event(
                        calendar_id=google_calendar_id,
                        event_id=row.google_event_id,
                        etag=row.google_etag,
                    )
        except ProviderError as error:
            row.sync_state = "CONFLICT" if isinstance(error, ProviderConflict) else "FAILED"
            row.sync_error = error.code
            if isinstance(error, ProviderConflict):
                row.pending_change = None
            row.save(update_fields=["pending_change", "sync_state", "sync_error", "updated_at"])
            failure = error
        except (DomainError, ConflictError) as error:
            # The availability check refused before a provider write. Release the intent
            # so staff can choose another slot instead of being stuck in this attempt.
            row.pending_change, row.sync_state, row.sync_error = None, "SYNCED", None
            row.save(update_fields=["pending_change", "sync_state", "sync_error", "updated_at"])
            _queue_confirmation(row, actor, only_if_tracked=True)
            failure = error
        else:
            row.starts_at, row.ends_at = start, end
            if action == "CANCELLED":
                row.state, row.cancelled_at = "CANCELLED", timezone.now()
            row.google_etag, row.sync_state, row.sync_error = remote.etag, "SYNCED", None
            row.last_synced_at, row.pending_change = timezone.now(), None
            row.version += 1
            row.save()
            _history(row, action, actor, reason)
            record_audit(actor=actor, action=AuditEvent.Action.UPDATE, entity=row)
            row.notification_jobs.filter(state="SCHEDULED").update(state="SUPERSEDED")
            _queue_confirmation(row, actor, only_if_tracked=True)
    if failure:
        if isinstance(failure, DomainError | ConflictError):
            raise failure
        if isinstance(failure, ProviderConflict):
            raise ConflictError("O evento foi alterado no Google. Atualize a agenda.")
        raise _provider_failure(failure)
    return row


def record_attendance(
    *,
    appointment: Appointment,
    attended: bool,
    expected_version: int,
    actor: User,
) -> Appointment:
    """Staff mark ATTENDED or NO_SHOW (never from RSVP). Calls journey.apply_attendance."""
    from apps.journey import services as journey_services

    target = "ATTENDED" if attended else "NO_SHOW"
    with transaction.atomic():
        if appointment.calendar_id:
            Calendar.objects.select_for_update().get(id=appointment.calendar_id)
        else:
            GoogleCalendarConnection.objects.select_for_update().get(
                id=appointment.personal_connection_id
            )
        _lock_contact(appointment.id)
        row = Appointment.objects.select_for_update().get(id=appointment.id)
        if row.state == target and expected_version in {row.version, row.version - 1}:
            return row
        if row.version != expected_version:
            raise ConflictError()
        if (
            row.state not in {"CONFIRMED", "EXPIRED"}
            or row.sync_state != "SYNCED"
            or row.pending_change
        ):
            raise DomainError("Confirme primeiro o estado desta consulta no calendário.")
        if row.ends_at > timezone.now():
            raise DomainError("Registe a presença depois do fim da consulta.")
        previous = row.state
        row.state, row.version = target, row.version + 1
        row.save(update_fields=["state", "version", "updated_at"])
        _history(row, "ATTENDANCE_RECORDED", actor)
        journey_services.apply_attendance(appointment=row, actor=actor)
        row.notification_jobs.filter(state="SCHEDULED").update(state="SUPERSEDED")
        record_audit(
            actor=actor,
            action=AuditEvent.Action.UPDATE,
            entity=row,
            changes={"state": [previous, target]},
        )
        return row


def expire_past_appointments(*, now: datetime) -> int:
    """CONFIRMED appointments past their end with no attendance become EXPIRED."""
    count = 0
    candidates = Appointment.objects.filter(
        state="CONFIRMED", ends_at__lte=now, sync_state="SYNCED", pending_change__isnull=True
    ).values_list("id", "calendar_id", "personal_connection_id")
    for appointment_id, calendar_id, connection_id in list(candidates):
        with transaction.atomic():
            if calendar_id:
                Calendar.objects.select_for_update().get(id=calendar_id)
            else:
                GoogleCalendarConnection.objects.select_for_update().get(id=connection_id)
            row = Appointment.objects.select_for_update().get(id=appointment_id)
            if (
                row.state != "CONFIRMED"
                or row.ends_at > now
                or row.pending_change
                or row.sync_state != "SYNCED"
            ):
                continue
            row.state, row.version = "EXPIRED", row.version + 1
            row.save(update_fields=["state", "version", "updated_at"])
            _history(row, "EXPIRED")
            row.notification_jobs.filter(state="SCHEDULED").update(state="SUPERSEDED")
            count += 1
    return count


def sync_calendar(*, calendar_id: UUID) -> int:
    """Pull Google changes with the sync token; record UPDATED_FROM_GOOGLE history."""
    with transaction.atomic():
        calendar = get_object_or_404(
            Calendar.objects.select_for_update(), id=calendar_id, is_active=True
        )
        try:
            page = providers.calendar().sync_events(
                calendar_id=calendar.google_calendar_id, sync_token=calendar.sync_token
            )
        except ProviderError as error:
            raise _provider_failure(error) from error
        changed, deferred = 0, False
        events = list(page.events)
        # Series-wide edits can return only the master, not its linked occurrences.
        # Refetch affected instances, discovering legacy metadata once on a series
        # change. Ordinary incremental syncs never reread all historical bookings.
        changed_series = {
            event.event_id for event in events if event.is_recurring_series or event.cancelled
        }
        absent = Appointment.objects.filter(
            calendar=calendar, google_event_id__isnull=False
        ).exclude(google_event_id__in=[event.event_id for event in events])
        if not page.full_sync:
            absent = (
                absent.filter(
                    Q(google_recurring_event_id__in=changed_series)
                    | Q(google_recurring_event_id__isnull=True)
                )
                if changed_series
                else absent.none()
            )
        for missing in absent:
            if missing.pending_change:
                deferred = True
                continue
            try:
                event = providers.calendar().get_event(
                    calendar_id=calendar.google_calendar_id, event_id=missing.google_event_id
                )
            except ProviderNotFound:
                event = CalendarEvent(missing.google_event_id, "missing", "", None, None, True)
            except ProviderError as error:
                raise _provider_failure(error) from error
            events.append(event)
        for event in events:
            row = (
                Appointment.objects.select_for_update()
                .filter(calendar=calendar, google_event_id=event.event_id)
                .first()
            )
            if row is None:
                continue
            if row.pending_change:
                deferred = True
                continue
            # Metadata discovery is not an appointment transition or history entry.
            recurring_event_id = event.recurring_event_id
            if event.cancelled and not recurring_event_id:
                recurring_event_id = row.google_recurring_event_id
            if row.google_recurring_event_id != recurring_event_id:
                row.google_recurring_event_id = recurring_event_id
                row.save(update_fields=["google_recurring_event_id"])
            if row.google_etag == event.etag:
                continue
            if event.cancelled and row.state in {"CONFIRMED", "EXPIRED"}:
                row.state, row.cancelled_at = "CANCELLED", timezone.now()
            if not event.cancelled:
                row.starts_at, row.ends_at = event.starts_at, event.ends_at
                if row.state == "EXPIRED" and row.ends_at > timezone.now():
                    row.state = "CONFIRMED"
            row.google_etag, row.sync_state, row.sync_error = event.etag, "SYNCED", None
            row.last_synced_at = timezone.now()
            row.version += 1
            row.save()
            _history(row, "UPDATED_FROM_GOOGLE")
            row.notification_jobs.filter(state="SCHEDULED").update(state="SUPERSEDED")
            record_audit(actor=None, action=AuditEvent.Action.UPDATE, entity=row)
            _queue_confirmation(row, only_if_tracked=True)
            changed += 1
        # Don't consume a change belonging to a pending write: its retry must reconcile first.
        if not deferred:
            calendar.sync_token = page.next_sync_token
        calendar.last_synced_at = timezone.now()
        calendar.save(update_fields=["sync_token", "last_synced_at", "updated_at"])
        return changed


def sync_personal_appointments(*, user=None) -> int:
    """Reconcile linked primary events using only the original account's current grant."""
    changed = 0
    linked = Appointment.objects.filter(
        personal_connection__isnull=False, google_event_id__isnull=False
    )
    if user is not None:
        linked = linked.filter(personal_connection__user=user)
    linked = linked.values_list("id", "personal_connection_id")
    for appointment_id, connection_id in list(linked):
        with transaction.atomic():
            owner = GoogleCalendarConnection.objects.select_for_update().get(id=connection_id)
            row = Appointment.objects.select_for_update().get(id=appointment_id)
            if (
                owner.state != GoogleCalendarConnection.State.CONNECTED
                or owner.google_subject != row.google_subject_at_booking
                or row.pending_change
            ):
                continue
            provider = providers.calendar_for_connection(owner)
            try:
                event = provider.get_event(
                    calendar_id=row.personal_google_calendar_id, event_id=row.google_event_id
                )
            except ProviderNotFound:
                event = CalendarEvent(row.google_event_id, "missing", "", None, None, True)
            except CalendarAuthorizationRequired:
                owner.state = GoogleCalendarConnection.State.RECONNECT_REQUIRED
                owner.save(update_fields=["state", "updated_at"])
                continue
            except ProviderError:
                continue
            if event.etag == row.google_etag:
                continue
            if event.cancelled and row.state in {"CONFIRMED", "EXPIRED"}:
                row.state, row.cancelled_at = "CANCELLED", timezone.now()
            elif not event.cancelled:
                row.starts_at, row.ends_at = event.starts_at, event.ends_at
                if row.state == "EXPIRED" and row.ends_at > timezone.now():
                    row.state = "CONFIRMED"
            row.google_etag, row.sync_state, row.sync_error = event.etag, "SYNCED", None
            row.last_synced_at = timezone.now()
            row.version += 1
            row.save()
            _history(row, "UPDATED_FROM_GOOGLE")
            row.notification_jobs.filter(state="SCHEDULED").update(state="SUPERSEDED")
            record_audit(actor=None, action=AuditEvent.Action.UPDATE, entity=row)
            changed += 1
    return changed


def dispatch_notification(*, job: NotificationJob) -> NotificationJob:
    """Messaging owns notification admission and honest provider outcomes."""
    from apps.messaging.services import dispatch_notification as dispatch_message_notification

    return dispatch_message_notification(job=job)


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
    sync_personal_appointments()
    return len(calendars)


def retry_appointment(
    *, appointment: Appointment, expected_version: int, actor: User
) -> Appointment:
    """Resume only the original stored operation; browser supplies no retry payload."""
    with transaction.atomic():
        if appointment.calendar_id:
            Calendar.objects.select_for_update().get(id=appointment.calendar_id)
        else:
            GoogleCalendarConnection.objects.select_for_update().get(
                id=appointment.personal_connection_id
            )
        row = Appointment.objects.select_for_update().get(id=appointment.id)
        if row.version != expected_version:
            raise ConflictError()
        intent = row.pending_change
        if intent:
            if intent["actor"] != str(actor.id):
                raise ConflictError("Só o autor pode retomar esta alteração.")
        elif row.sync_state == "SYNCED":
            _queue_confirmation(row, actor, only_if_tracked=True)
            return row
        elif row.google_event_id:
            raise ConflictError("Atualize a agenda antes de voltar a alterar esta consulta.")
        elif row.created_by_id != actor.id:
            raise ConflictError("Só o autor pode retomar esta marcação.")
    if intent:
        if intent["action"] == "EXPORT":
            return export_backend_appointment(
                appointment_id=row.id,
                expected_version=intent["version"],
                target_calendar_id=UUID(intent["target_calendar"]),
                actor=actor,
            )
        return _change(
            row,
            intent["version"],
            actor,
            intent["action"],
            starts_at=datetime.fromisoformat(intent["start"]),
            ends_at=datetime.fromisoformat(intent["end"]),
            reason=intent["reason"],
        )
    return book_appointment(
        contact_id=None if row.booking_contact_name else row.contact_id,
        contact_name=row.booking_contact_name or None,
        calendar_id=row.calendar_id,
        service_id=row.service_id,
        starts_at=row.starts_at,
        ends_at=row.ends_at,
        client_request_key=row.client_request_key,
        actor=actor,
    )


def export_backend_appointment(
    *, appointment_id: UUID, expected_version: int, target_calendar_id: UUID, actor: User
) -> Appointment:
    """Export one explicitly selected clinic record, recovering uncertain creates by request key."""
    intent = {
        "action": "EXPORT",
        "version": expected_version,
        "actor": str(actor.id),
        "target_calendar": str(target_calendar_id),
    }
    with transaction.atomic():
        target = get_object_or_404(
            Calendar.objects.select_for_update(), id=target_calendar_id, is_active=True
        )
        row = get_object_or_404(
            Appointment.objects.select_for_update(),
            id=appointment_id,
            calendar__isnull=False,
        )
        if (
            row.version == expected_version + 1
            and row.calendar_id == target.id
            and row.sync_state == "SYNCED"
            and row.google_event_id
            and row.history.filter(
                appointment_version=row.version, event_type="EXPORTED_TO_GOOGLE"
            ).exists()
        ):
            _queue_confirmation(row, actor)
            return row
        if row.version != expected_version:
            raise ConflictError()
        if row.pending_change and row.pending_change != intent:
            raise ConflictError("Existe uma exportação por confirmar. Retome essa operação.")
        if row.state == "CANCELLED":
            raise DomainError("Esta consulta não pode ser exportada.")
        if row.calendar.is_active and row.calendar_id != target.id:
            raise ConflictError("Escolha o calendário associado à consulta.")
        if (
            Appointment.objects.filter(
                calendar=target, starts_at__lt=row.ends_at, ends_at__gt=row.starts_at
            )
            .exclude(id=row.id)
            .exclude(state="CANCELLED")
            .exists()
        ):
            raise ConflictError("Este horário já tem uma consulta no calendário de destino.")
        recovering = row.pending_change is not None
        if not recovering:
            row.pending_change, row.sync_state = intent, "PENDING"
            row.save(update_fields=["pending_change", "sync_state", "updated_at"])

    failure = None
    with transaction.atomic():
        Calendar.objects.select_for_update().get(id=target_calendar_id)
        _lock_contact(appointment_id)
        row = Appointment.objects.select_for_update().get(id=appointment_id)
        if row.version != expected_version or row.pending_change != intent:
            raise ConflictError()
        existing = recovered = None
        create_attempted = False
        try:
            provider = providers.calendar()
            if row.calendar_id == target.id and row.google_event_id:
                with suppress(ProviderNotFound):
                    existing = provider.get_event(
                        calendar_id=target.google_calendar_id, event_id=row.google_event_id
                    )
            recovered = provider.find_event(
                calendar_id=target.google_calendar_id, request_key=row.client_request_key
            )
            if existing and (
                existing.cancelled
                or existing.starts_at != row.starts_at
                or existing.ends_at != row.ends_at
            ):
                raise ConflictError("O evento associado mudou no Google Calendar.")
            if recovered and (
                recovered.cancelled
                or recovered.starts_at != row.starts_at
                or recovered.ends_at != row.ends_at
            ):
                raise ConflictError("O evento associado mudou no Google Calendar.")
            event = existing or recovered
            busy = provider.list_events(
                calendar_id=target.google_calendar_id, start=row.starts_at, end=row.ends_at
            )
            if any(item.event_id != getattr(event, "event_id", None) for item in busy):
                raise ConflictError("Este horário está ocupado no Google Calendar.")
            if event is None:
                create_attempted = True
                event = provider.create_event(
                    calendar_id=target.google_calendar_id,
                    request_key=row.client_request_key,
                    draft=_draft(row, include_booker=True),
                )
            if event.cancelled or event.starts_at != row.starts_at or event.ends_at != row.ends_at:
                raise ConflictError("O Google Calendar devolveu um evento diferente.")
            if _linked_elsewhere(target.google_calendar_id, event.event_id, row):
                raise ConflictError("Este evento já está associado a outra consulta.")
        except ConflictError as error:
            if (
                create_attempted
                or (recovering and existing is None)
                or (recovered is not None and existing is None)
            ):
                raise
            row.pending_change, row.sync_state, row.sync_error = None, "FAILED", "CONFLICT"
            row.save(update_fields=["pending_change", "sync_state", "sync_error", "updated_at"])
            failure = error
        except ProviderError as error:
            row.sync_state, row.sync_error = "FAILED", error.code
            row.save(update_fields=["sync_state", "sync_error", "updated_at"])
            failure = error
        else:
            if not row.google_event_id:  # a booking that Google refused before
                _mark_first_consultation(row, actor)
            row.calendar = target
            row.google_recurring_event_id = event.recurring_event_id
            row.google_event_id, row.google_etag = event.event_id, event.etag
            row.pending_change, row.sync_state, row.sync_error = None, "SYNCED", None
            row.last_synced_at = timezone.now()
            row.version += 1
            row.save()
            _history(row, "EXPORTED_TO_GOOGLE", actor)
            record_audit(actor=actor, action=AuditEvent.Action.UPDATE, entity=row)
            _queue_confirmation(row, actor)
    if failure:
        if isinstance(failure, ProviderError):
            raise _provider_failure(failure)
        raise failure
    return row


def _lock_google_import_event(calendar_id: str, event_id: str) -> None:
    """All grants importing one physical Google event share the same transaction lock."""
    identity = f"google-event:{len(calendar_id)}:{calendar_id}{event_id}"
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", [identity])


def _linked_elsewhere(google_calendar_id: str, event_id: str, appointment) -> bool:
    """Another appointment already links this physical event through any grant."""
    rows = (
        Appointment.objects.filter(google_event_id=event_id)
        .exclude(id=appointment.id)
        .select_related("calendar")
        .only("calendar__google_calendar_id", "personal_google_calendar_id")
    )
    return any(
        google_calendar_id
        in {row.personal_google_calendar_id, row.calendar and row.calendar.google_calendar_id}
        for row in rows
    )


def _claimed_by_other(event_id: str, appointment=None) -> bool:
    """An app-published event belongs to its stored request, even while its create is uncertain.
    The claim is committed before the provider write, so the import lock needs no booking lock."""
    key = event_request_key(event_id)
    rows = Appointment.objects.filter(client_request_key=key) if key else Appointment.objects.none()
    if appointment:
        rows = rows.exclude(id=appointment.id)
    return rows.exists()


def import_google_event(
    *, calendar_id: UUID, google_event_id: str, reviewed_etag: str, contact_id: UUID, actor: User
) -> Appointment:
    """Import only an explicitly selected live clinic event for an existing contact."""
    with transaction.atomic():
        # Before the calendar, as in a booking: a merge locks both tables in that order, and
        # PostgreSQL opens this one to save an appointment, even without a personal connection.
        GoogleCalendarConnection.objects.select_for_update().filter(user=actor).first()
        calendar = get_object_or_404(
            Calendar.objects.select_for_update(), id=calendar_id, is_active=True
        )
        contact_id = surviving_id(contact_id=contact_id)  # under that lock, as in a booking
        _lock_google_import_event(calendar.google_calendar_id, google_event_id)
        existing = Appointment.objects.filter(
            calendar=calendar, google_event_id=google_event_id
        ).first()
        if existing:
            if existing.contact_id != contact_id:
                raise ConflictError("Este evento já está associado a outro contacto.")
            return existing
        personal_links = Appointment.objects.filter(
            personal_connection__isnull=False, google_event_id=google_event_id
        ).only("personal_google_calendar_id")
        if any(
            row.personal_google_calendar_id == calendar.google_calendar_id for row in personal_links
        ):
            raise ConflictError("Este evento já está associado a uma consulta pessoal.")
        if _claimed_by_other(google_event_id):
            raise ConflictError("Este evento já está associado a outra consulta.")
        contact = get_object_or_404(
            Contact.objects.select_for_update(),
            id=contact_id,
            archived_at__isnull=True,
            anonymized_at__isnull=True,
            merged_into__isnull=True,
        )
        try:
            event = providers.calendar().get_event(
                calendar_id=calendar.google_calendar_id, event_id=google_event_id
            )
        except ProviderError as error:
            raise _provider_failure(error) from error
        if event.cancelled or not event.starts_at or not event.ends_at:
            raise DomainError("Este evento já não pode ser importado.")
        if event.etag != reviewed_etag:
            raise ConflictError("O evento mudou no Google Calendar. Atualize a revisão.")
        if (
            Appointment.objects.filter(
                calendar=calendar, starts_at__lt=event.ends_at, ends_at__gt=event.starts_at
            )
            .exclude(state="CANCELLED")
            .exists()
        ):
            raise ConflictError("Já existe uma consulta neste horário.")
        row = Appointment.objects.create(
            calendar=calendar,
            contact=contact,
            created_by=actor,
            starts_at=event.starts_at,
            ends_at=event.ends_at,
            client_request_key=uuid.uuid5(uuid.NAMESPACE_URL, f"{calendar.id}:{event.event_id}"),
            google_event_id=event.event_id,
            google_recurring_event_id=event.recurring_event_id or "",
            google_etag=event.etag,
            sync_state="SYNCED",
            last_synced_at=timezone.now(),
        )
        _history(row, "CREATED", actor, "Importada do Google Calendar.")
        record_audit(actor=actor, action=AuditEvent.Action.CREATE, entity=row)
        return row


def import_personal_google_event(
    *, calendar_id: UUID, google_event_id: str, reviewed_etag: str, contact_id: UUID, actor: User
) -> Appointment:
    """Import an explicitly reviewed event owned by this staff member's selected grant."""
    with transaction.atomic():
        connection = get_object_or_404(
            GoogleCalendarConnection.objects.select_for_update(),
            user=actor,
            state=GoogleCalendarConnection.State.CONNECTED,
        )
        contact_id = surviving_id(contact_id=contact_id)  # under that lock, as in a booking
        selection = get_object_or_404(
            GoogleCalendarSelection.objects.select_for_update(),
            id=calendar_id,
            connection=connection,
        )
        _lock_google_import_event(selection.google_calendar_id, google_event_id)
        key = _personal_event_key(
            connection.id, connection.google_subject, selection.google_calendar_id, google_event_id
        )
        existing = Appointment.objects.filter(personal_event_key=key).first()
        personal_links = Appointment.objects.filter(
            personal_connection__isnull=False, google_event_id=google_event_id
        )
        if existing:
            personal_links = personal_links.exclude(id=existing.id)
        if any(
            row.personal_google_calendar_id == selection.google_calendar_id
            for row in personal_links.only("personal_google_calendar_id")
        ):
            raise ConflictError("Este evento já está associado a uma consulta pessoal.")
        if Appointment.objects.filter(
            calendar__google_calendar_id=selection.google_calendar_id,
            google_event_id=google_event_id,
        ).exists():
            raise ConflictError("Este evento já está associado a uma consulta da clínica.")
        if _claimed_by_other(google_event_id, existing):
            raise ConflictError("Este evento já está associado a outra consulta.")
        contact = get_object_or_404(
            Contact.objects.select_for_update(),
            id=contact_id,
            archived_at__isnull=True,
            anonymized_at__isnull=True,
            merged_into__isnull=True,
        )
        try:
            event = providers.calendar_for_connection(connection).get_event(
                calendar_id=selection.google_calendar_id, event_id=google_event_id
            )
        except ProviderError as error:
            raise _provider_failure(error) from error
        if event.cancelled or not event.starts_at or not event.ends_at:
            raise DomainError("Este evento já não pode ser importado.")
        if event.etag != reviewed_etag:
            raise ConflictError("O evento mudou no Google Calendar. Atualize a revisão.")
        if existing:
            if existing.contact_id != contact_id:
                raise ConflictError("Este evento já está associado a outro contacto.")
            if existing.google_etag != event.etag:
                raise ConflictError("A consulta mudou no Google Calendar. Atualize a agenda.")
            return existing
        overlapping_rows = Appointment.objects.filter(
            personal_connection=connection,
            starts_at__lt=event.ends_at,
            ends_at__gt=event.starts_at,
        ).exclude(state="CANCELLED")
        if any(
            row.personal_google_calendar_id == selection.google_calendar_id
            and row.google_subject_at_booking == connection.google_subject
            for row in overlapping_rows.only(
                "personal_google_calendar_id", "google_subject_at_booking"
            )
        ):
            raise ConflictError("Já existe uma consulta neste horário.")
        row = Appointment.objects.create(
            personal_connection=connection,
            google_subject_at_booking=connection.google_subject,
            personal_google_calendar_id=selection.google_calendar_id,
            contact=contact,
            created_by=actor,
            starts_at=event.starts_at,
            ends_at=event.ends_at,
            client_request_key=uuid.uuid5(
                uuid.NAMESPACE_URL,
                f"{connection.id}:{connection.google_subject}:"
                f"{selection.google_calendar_id}:{event.event_id}",
            ),
            google_event_id=event.event_id,
            personal_event_key=key,
            google_recurring_event_id=event.recurring_event_id or "",
            google_etag=event.etag,
            sync_state="SYNCED",
            last_synced_at=timezone.now(),
        )
        _history(row, "CREATED", actor, "Importada do Google Calendar pessoal.")
        record_audit(actor=actor, action=AuditEvent.Action.CREATE, entity=row)
        return row


def _personal_event_key(connection_id, subject, calendar_id, event_id):
    return blind_index(
        f"{connection_id}:{subject}:{calendar_id}:{event_id}", purpose="personal-calendar-event"
    )
