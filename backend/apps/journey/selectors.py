from uuid import UUID

from django.db.models import Case, QuerySet, When
from django.shortcuts import get_object_or_404

from .models import ClinicService, FollowUp, JourneyCard, JourneyStage, Note, StageHistory

STAGE_POSITION = Case(
    *(When(stage=stage, then=position) for position, stage in enumerate(JourneyStage.values))
)


def _cards() -> QuerySet[JourneyCard]:
    """Cards with what they show. Private contact data stays unread: nothing here needs it, and
    reading the citizen card is an audited action (RNF-09)."""
    return JourneyCard.objects.select_related("contact", "service_of_interest", "owner").defer(
        "contact__phone", "contact__email", "contact__address", "contact__citizen_card"
    )


def board(*, owner_id: UUID | None = None, service_id: UUID | None = None) -> QuerySet[JourneyCard]:
    """The cards of everyone in the contact list, in board order; the ones that have been
    longest in their stage come first (RF-05, RF-06)."""
    cards = _cards().filter(
        contact__archived_at__isnull=True,
        contact__anonymized_at__isnull=True,
        contact__merged_into__isnull=True,
    )
    if owner_id is not None:
        cards = cards.filter(owner_id=owner_id)
    if service_id is not None:
        cards = cards.filter(service_of_interest_id=service_id)
    return cards.order_by(STAGE_POSITION, "stage_entered_at", "id")


def card_history(*, card_id: UUID) -> QuerySet[StageHistory]:
    """Every step of one card, newest first."""
    return (
        StageHistory.objects.filter(card_id=card_id)
        .select_related("actor")
        .order_by("-card_version")
    )


def due_follow_ups(*, owner_id: UUID | None = None) -> QuerySet[FollowUp]:
    """Open follow-ups by due date, for the dashboard (RF-20) and the board."""
    tasks = FollowUp.objects.filter(
        state=FollowUp.State.OPEN,
        contact__anonymized_at__isnull=True,
        contact__merged_into__isnull=True,
    )
    if owner_id is not None:
        tasks = tasks.filter(owner_id=owner_id)
    return tasks.order_by("due_at", "id")


def active_services() -> QuerySet[ClinicService]:
    return ClinicService.objects.filter(is_active=True).order_by("label")


def get_card(*, card_id: UUID) -> JourneyCard:
    return get_object_or_404(_cards(), id=card_id)


def contact_notes(*, contact_id: UUID) -> QuerySet[Note]:
    return Note.objects.filter(contact_id=contact_id).order_by("-created_at")


def get_follow_up(*, follow_up_id: UUID) -> FollowUp:
    return get_object_or_404(FollowUp, id=follow_up_id)
