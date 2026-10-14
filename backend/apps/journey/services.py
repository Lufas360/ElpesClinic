"""Journey board writes (RF-05–RF-07, RF-11, R-STATE-STAGE)."""

from datetime import datetime
from uuid import UUID

from apps.accounts.models import User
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


def apply_attendance(*, appointment: Appointment) -> StageHistory | None:
    """The only automatic transition (RF-11): when the contact's first consultation is marked
    ATTENDED or NO_SHOW and the card is in PRIMEIRA_CONSULTA_MARCADA, move it to REALIZADA or
    FALTOU. Called by scheduling.record_attendance, explicitly and in the same transaction."""
    raise NotImplementedError("TEE-58")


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
