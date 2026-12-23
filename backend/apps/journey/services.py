"""Journey board writes (RF-05–RF-07, RF-11, R-STATE-STAGE)."""

from datetime import datetime
from uuid import UUID

from django.db import transaction
from django.db.models import Model
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.accounts.models import User
from apps.contacts.models import Contact
from apps.core.errors import ConflictError, DomainError
from apps.core.models import AuditEvent
from apps.core.services import record_audit
from apps.scheduling.models import Appointment

from . import selectors
from .models import ClinicService, FollowUp, JourneyCard, JourneyStage, Note, StageHistory


def _lock_card(card: JourneyCard, expected_version: int) -> JourneyCard:
    """Lock the contact, then its card: the order booking and attendance use. Refuses a card
    that left the board and a version someone else already changed. Callers answer with
    `selectors.get_card` before the lock goes, so nobody else's change is in their answer."""
    contact = (
        Contact.objects.select_for_update(no_key=True)
        .only("archived_at", "anonymized_at", "merged_into")
        .get(pk=card.contact_id)
    )
    current = JourneyCard.objects.select_for_update().get(pk=card.pk)
    if contact.archived_at or contact.anonymized_at or contact.merged_into_id:
        raise DomainError({"code": "contact_unavailable", "message": "Contacto indisponível."})
    if current.version != expected_version:
        raise ConflictError()
    return current


def _enter_stage(
    card: JourneyCard,
    stage: JourneyStage,
    *,
    source: StageHistory.Source,
    actor: User | None,
    reason: str = "",
    appointment: Appointment | None = None,
) -> StageHistory:
    """Move a locked card and record the step. The audit names the stages, never the reason."""
    previous = card.stage
    card.stage, card.stage_entered_at = stage, timezone.now()
    card.withdrawal_reason = reason if stage == JourneyStage.DESISTIU else ""
    card.version += 1
    card.save()
    history = StageHistory.objects.create(
        card=card,
        card_version=card.version,
        from_stage=previous,
        to_stage=stage,
        source=source,
        appointment=appointment,
        actor=actor,
        reason=reason,
    )
    record_audit(
        actor=actor,
        action=AuditEvent.Action.UPDATE,
        entity=card,
        changes={"stage": [previous, stage]},
    )
    return history


@transaction.atomic
def move_card(
    *,
    card: JourneyCard,
    to_stage: JourneyStage,
    expected_version: int,
    actor: User,
    reason: str = "",
) -> JourneyCard:
    """Manual move (drag or keyboard, RNF-07). Compare-and-swap; writes StageHistory.
    Moving to DESISTIU requires `reason` (stored as withdrawal_reason, RF-07). Appointments
    never change with it (R-STATE-STAGE)."""
    reason = reason.strip()
    if to_stage not in JourneyStage.values:
        raise ValidationError({"to_stage": "Etapa desconhecida."})
    if to_stage == JourneyStage.DESISTIU and not reason:
        raise ValidationError({"reason": "Indique o motivo da desistência."})
    card = _lock_card(card, expected_version)
    if card.stage == to_stage:
        raise DomainError({"code": "same_stage", "message": "O contacto já está nesta etapa."})
    _enter_stage(
        card, JourneyStage(to_stage), source=StageHistory.Source.MANUAL, actor=actor, reason=reason
    )
    return selectors.get_card(card_id=card.id)


@transaction.atomic
def apply_attendance(*, appointment: Appointment, actor: User | None = None) -> StageHistory | None:
    """The only automatic transition (RF-11): when the contact's first consultation is marked
    ATTENDED or NO_SHOW and the card is in PRIMEIRA_CONSULTA_MARCADA, move it to REALIZADA or
    FALTOU. Called by scheduling.record_attendance, explicitly and in the same transaction."""
    if not appointment.is_first_consultation or appointment.state not in {"ATTENDED", "NO_SHOW"}:
        return None
    card = JourneyCard.objects.select_for_update().filter(contact_id=appointment.contact_id).first()
    if card is None or card.stage != JourneyStage.PRIMEIRA_CONSULTA_MARCADA:
        return None
    return _enter_stage(
        card,
        JourneyStage.REALIZADA if appointment.state == "ATTENDED" else JourneyStage.FALTOU,
        source=StageHistory.Source.ATTENDANCE,
        appointment=appointment,
        actor=actor,
    )


def _set_reference(card: JourneyCard, field: str, value: Model | None, actor: User) -> JourneyCard:
    """Point `field` of a locked card at `value` and audit the ids. Repeating the current value
    changes nothing."""
    before, after = getattr(card, f"{field}_id"), value.pk if value else None
    if before != after:
        setattr(card, field, value)
        card.version += 1
        card.save()
        record_audit(
            actor=actor,
            action=AuditEvent.Action.UPDATE,
            entity=card,
            changes={field: [str(before) if before else None, str(after) if after else None]},
        )
    return selectors.get_card(card_id=card.id)


def _lock_active(row: Model) -> bool:
    """Whether a staff member or service is still active; retiring it now waits for this change.
    Taken after the contact, as follow-ups do."""
    rows = type(row).objects.select_for_update(no_key=True)
    return rows.filter(pk=row.pk, is_active=True).exists()


@transaction.atomic
def set_service_of_interest(
    *, card: JourneyCard, service: ClinicService | None, expected_version: int, actor: User
) -> JourneyCard:
    """A new interest replaces the old one on the same card (RF-05). Compare-and-swap."""
    card = _lock_card(card, expected_version)
    if service and not _lock_active(service):
        raise DomainError({"code": "service_unavailable", "message": "Serviço indisponível."})
    return _set_reference(card, "service_of_interest", service, actor)


@transaction.atomic
def assign_owner(
    *, card: JourneyCard, owner: User | None, expected_version: int, actor: User
) -> JourneyCard:
    """Set or clear the staff member responsible for the card. Compare-and-swap."""
    card = _lock_card(card, expected_version)
    if owner and not _lock_active(owner):
        raise DomainError({"code": "owner_unavailable", "message": "Responsável indisponível."})
    return _set_reference(card, "owner", owner, actor)


def add_note(*, contact_id: UUID, body: str, author: User) -> Note:
    """Add an encrypted CRM note (not a clinical record, R-SCOPE). Bumps last_activity_at."""
    raise NotImplementedError("TEE-58")


@transaction.atomic
def create_follow_up(
    *, contact_id: UUID, title: str, due_at: datetime, owner: User, waiting_on: str, actor: User
) -> FollowUp:
    """Create an OPEN follow-up with owner, due date and who is waiting (RF-07)."""
    if actor is None:
        raise PermissionDenied()
    return _create_follow_up(
        contact_id=contact_id,
        title=title,
        due_at=due_at,
        owner=owner,
        waiting_on=waiting_on,
        actor=actor,
    )


@transaction.atomic
def create_system_follow_up(
    *, contact_id: UUID, title: str, due_at: datetime, owner: User, waiting_on: str
) -> FollowUp:
    """Trusted internal automation boundary; never impersonate a staff actor."""
    return _create_follow_up(
        contact_id=contact_id,
        title=title,
        due_at=due_at,
        owner=owner,
        waiting_on=waiting_on,
        actor=None,
    )


def _create_follow_up(
    *,
    contact_id: UUID,
    title: str,
    due_at: datetime,
    owner: User,
    waiting_on: str,
    actor: User | None,
) -> FollowUp:
    """Shared validation and persistence; callers own the atomic transaction."""
    title = title.strip()
    if not title or len(title) > 200:
        raise ValidationError({"title": "Indique um título entre 1 e 200 caracteres."})
    if waiting_on not in FollowUp.WaitingOn.values:
        raise ValidationError({"waiting_on": "Indique quem deve responder."})
    if timezone.is_naive(due_at):
        raise ValidationError({"due_at": "Indique a data com fuso horário."})
    contact = get_object_or_404(Contact.objects.select_for_update(), pk=contact_id)
    if contact.archived_at or contact.anonymized_at or contact.merged_into_id:
        raise DomainError({"code": "contact_unavailable", "message": "Contacto indisponível."})
    owner = (
        User.objects.select_for_update()
        .filter(pk=getattr(owner, "pk", None), is_active=True)
        .first()
    )
    if owner is None:
        raise DomainError({"code": "owner_unavailable", "message": "Responsável indisponível."})
    if actor is not None and not User.objects.filter(pk=actor.pk, is_active=True).exists():
        raise PermissionDenied()
    follow_up = FollowUp.objects.create(
        contact=contact,
        title=title,
        due_at=due_at,
        owner=owner,
        waiting_on=waiting_on,
        created_by=actor,
    )
    record_audit(actor=actor, action=AuditEvent.Action.CREATE, entity=follow_up)
    return follow_up


def complete_follow_up(*, follow_up: FollowUp, expected_version: int, actor: User) -> FollowUp:
    """Mark DONE and set completed_at. Compare-and-swap."""
    raise NotImplementedError("TEE-58")
