"""Journey board writes (RF-05–RF-07, RF-11, R-STATE-STAGE)."""

from datetime import datetime
from uuid import UUID

from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.core.models import AuditEvent
from apps.core.services import record_audit
from apps.scheduling.models import Appointment

from .models import ClinicService, FollowUp, JourneyCard, JourneyStage, Note, StageHistory


def move_card(
    *,
    card: JourneyCard,
    to_stage: JourneyStage,
    expected_version: int,
    actor: User,
    reason: str = "",
) -> JourneyCard:
    """Manual move (drag or keyboard, RNF-07). Compare-and-swap; writes StageHistory.
    Moving to DESISTIU requires `reason` (stored as withdrawal_reason, RF-07)."""
    raise NotImplementedError("TEE-58")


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
    previous = card.stage
    card.stage = JourneyStage.REALIZADA if appointment.state == "ATTENDED" else JourneyStage.FALTOU
    card.stage_entered_at = timezone.now()
    card.version += 1
    card.save()
    history = StageHistory.objects.create(
        card=card,
        card_version=card.version,
        from_stage=previous,
        to_stage=card.stage,
        source="ATTENDANCE",
        appointment=appointment,
        actor=actor,
    )
    record_audit(
        actor=actor,
        action=AuditEvent.Action.UPDATE,
        entity=card,
        changes={"stage": [previous, card.stage]},
    )
    return history


def set_service_of_interest(
    *, card: JourneyCard, service: ClinicService | None, expected_version: int, actor: User
) -> JourneyCard:
    """A new interest replaces the old one on the same card (RF-05). Compare-and-swap."""
    raise NotImplementedError("TEE-58")


def assign_owner(
    *, card: JourneyCard, owner: User | None, expected_version: int, actor: User
) -> JourneyCard:
    """Set or clear the staff member responsible for the card. Compare-and-swap."""
    raise NotImplementedError("TEE-58")


def add_note(*, contact_id: UUID, body: str, author: User) -> Note:
    """Add an encrypted CRM note (not a clinical record, R-SCOPE). Bumps last_activity_at."""
    raise NotImplementedError("TEE-58")


def create_follow_up(
    *, contact_id: UUID, title: str, due_at: datetime, owner: User, waiting_on: str, actor: User
) -> FollowUp:
    """Create an OPEN follow-up with owner, due date and who is waiting (RF-07)."""
    raise NotImplementedError("TEE-58")


def complete_follow_up(*, follow_up: FollowUp, expected_version: int, actor: User) -> FollowUp:
    """Mark DONE and set completed_at. Compare-and-swap."""
    raise NotImplementedError("TEE-58")
