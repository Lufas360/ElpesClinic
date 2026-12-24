"""Journey board writes (RF-05–RF-07, RF-11, R-STATE-STAGE)."""

from datetime import datetime
from uuid import UUID, uuid4

from django.db import transaction
from django.db.models import Model
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.accounts.models import User
from apps.contacts.models import Contact
from apps.contacts.services import require_available
from apps.core.errors import ConflictError, DomainError
from apps.core.models import AuditEvent
from apps.core.services import record_audit
from apps.scheduling.models import Appointment

from . import selectors
from .models import ClinicService, FollowUp, JourneyCard, JourneyStage, Note, StageHistory


def _lock_contact(contact_id: UUID) -> Contact:
    """Lock the contact before anything of theirs, the order booking and attendance use. Reads
    only whether they are still in the contact list, never their private data."""
    contacts = Contact.objects.select_for_update(no_key=True)
    return get_object_or_404(
        contacts.only("archived_at", "anonymized_at", "merged_into"), pk=contact_id
    )


def _lock_card(card: JourneyCard, expected_version: int) -> JourneyCard:
    """Refuses a card that left the board and a version someone else already changed. Callers
    answer with `selectors.get_card` before the lock goes, so nobody else's change is in their
    answer."""
    contact = _lock_contact(card.contact_id)
    current = JourneyCard.objects.select_for_update().get(pk=card.pk)
    require_available(contact=contact)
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
    entered_at: datetime | None = None,
) -> StageHistory:
    """Move a locked card and record the step. The audit names the stages, never the reason.
    `entered_at` is for a merged card, which only catches up with where the person already was
    and may be there itself."""
    previous = card.stage
    card.stage, card.stage_entered_at = stage, entered_at or timezone.now()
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
    if previous != stage:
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


def merge_cards(*, kept: Contact, left: Contact, actor: User) -> None:
    """One person, one card (RF-05): the card of `kept` goes as far along the board as either
    was, since when they got there, and gets the interest and owner it lacks. Desistiu stays only
    when it was their latest step. Called by contacts.resolve_duplicate, which holds both contacts;
    the other card keeps its steps, and `selectors.card_history` shows them too, with the merge."""
    cards = JourneyCard.objects.select_for_update().filter(contact__in=[kept, left]).order_by("id")
    card, other = sorted(cards, key=lambda row: row.contact_id == left.id)
    ahead = max(card, other, key=lambda row: selectors.last_step(card=row))
    if ahead.stage != JourneyStage.DESISTIU:  # an earlier withdrawal no longer counts
        order = [JourneyStage.DESISTIU, *JourneyStage.values]
        ahead = min(card, other, key=lambda row: (-order.index(row.stage), row.stage_entered_at))
    _enter_stage(
        card,
        JourneyStage(ahead.stage),
        source=StageHistory.Source.MERGE,
        actor=actor,
        reason=ahead.withdrawal_reason,
        entered_at=ahead.stage_entered_at,
    )
    for field in ("service_of_interest", "owner"):
        theirs = getattr(other, field)
        if theirs and getattr(card, field) is None and _lock_active(theirs):
            _set_reference(card, field, theirs, actor)


def _lock_active(row: Model) -> bool:
    """Whether a staff member or service is still active; retiring it now waits for this change.
    Taken after the contact, as follow-ups do."""
    rows = row.__class__.objects.select_for_update(no_key=True)  # also for the signed-in user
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


def _already_written(model: type[Model], row_id: UUID | None, details: dict) -> Model | None:
    """What an earlier copy of this request wrote, when the page chose the id and the answer was
    lost, whoever sends it now. The caller holds the contact, so two copies never write at once, and
    asks this before it refuses anything that can change since, such as a contact merged since."""
    row = model.objects.filter(pk=row_id).first() if row_id else None
    if row and any(getattr(row, field) != value for field, value in details.items()):
        raise ConflictError()
    return row


@transaction.atomic
def add_note(*, contact_id: UUID, body: str, author: User, note_id: UUID | None = None) -> Note:
    """Add an encrypted CRM note (not a clinical record, R-SCOPE). The same request again, with
    the `note_id` its page chose, returns the same note."""
    body = body.strip()
    if not body:
        raise ValidationError({"body": "Escreva a nota."})
    contact = _lock_contact(contact_id)
    now_with = contact.merged_into_id or contact.id
    details = {"contact_id": now_with, "body": body}
    if written := _already_written(Note, note_id, details):
        return written
    require_available(contact=contact)
    note = Note.objects.create(id=note_id or uuid4(), author=author, **details)
    record_audit(actor=author, action=AuditEvent.Action.CREATE, entity=note)
    return note


@transaction.atomic
def create_follow_up(
    *,
    contact_id: UUID,
    title: str,
    due_at: datetime,
    owner: User,
    waiting_on: str,
    actor: User,
    follow_up_id: UUID | None = None,
) -> FollowUp:
    """Create an OPEN follow-up with owner, due date and who is waiting (RF-07). The same request
    again, with the `follow_up_id` its page chose, returns the same task."""
    if actor is None:
        raise PermissionDenied()
    follow_up = _create_follow_up(
        follow_up_id=follow_up_id,
        contact_id=contact_id,
        title=title,
        due_at=due_at,
        owner=owner,
        waiting_on=waiting_on,
        actor=actor,
    )
    return selectors.get_follow_up(follow_up_id=follow_up.id)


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
    follow_up_id: UUID | None = None,
) -> FollowUp:
    """Shared validation and persistence; callers own the atomic transaction."""
    title = title.strip()
    if not title or len(title) > 200:
        raise ValidationError({"title": "Indique um título entre 1 e 200 caracteres."})
    if waiting_on not in FollowUp.WaitingOn.values:
        raise ValidationError({"waiting_on": "Indique quem deve responder."})
    if timezone.is_naive(due_at):
        raise ValidationError({"due_at": "Indique a data com fuso horário."})
    contact = _lock_contact(contact_id)
    details = {
        "contact_id": contact.merged_into_id or contact.id,
        "title": title,
        "due_at": due_at,
        "owner": owner,
        "waiting_on": waiting_on,
    }
    if written := _already_written(FollowUp, follow_up_id, details):
        return written
    require_available(contact=contact)
    if owner is None or not _lock_active(owner):
        raise DomainError({"code": "owner_unavailable", "message": "Responsável indisponível."})
    if actor is not None and not User.objects.filter(pk=actor.pk, is_active=True).exists():
        raise PermissionDenied()
    follow_up = FollowUp.objects.create(id=follow_up_id or uuid4(), created_by=actor, **details)
    record_audit(actor=actor, action=AuditEvent.Action.CREATE, entity=follow_up)
    return follow_up


@transaction.atomic
def complete_follow_up(*, follow_up: FollowUp, expected_version: int, actor: User) -> FollowUp:
    """Mark DONE and set completed_at. Compare-and-swap; closing it again returns the closed
    task, so a lost answer or a second person ends in the same place."""
    contact = _lock_contact(follow_up.contact_id)
    current = FollowUp.objects.select_for_update().get(pk=follow_up.pk)
    if current.contact_id != contact.id:
        raise ConflictError()
    if contact.anonymized_at or contact.merged_into_id:  # archived contacts keep their tasks
        raise DomainError({"code": "contact_unavailable", "message": "Contacto indisponível."})
    if current.state == FollowUp.State.DONE and current.version == expected_version + 1:
        return selectors.get_follow_up(follow_up_id=current.id)
    if current.version != expected_version:
        raise ConflictError()
    if current.state != FollowUp.State.OPEN:
        raise DomainError({"code": "follow_up_not_open", "message": "Esta tarefa já foi fechada."})
    current.state, current.completed_at = FollowUp.State.DONE, timezone.now()
    current.version += 1
    current.save()
    record_audit(
        actor=actor,
        action=AuditEvent.Action.UPDATE,
        entity=current,
        changes={"state": [FollowUp.State.OPEN, FollowUp.State.DONE]},
    )
    return selectors.get_follow_up(follow_up_id=current.id)
