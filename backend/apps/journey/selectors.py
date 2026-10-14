from uuid import UUID

from django.db.models import QuerySet
from django.shortcuts import get_object_or_404

from .models import ClinicService, FollowUp, JourneyCard, Note, StageHistory


def board(*, owner_id: UUID | None = None, service_id: UUID | None = None) -> QuerySet[JourneyCard]:
    """Every card with its contact, ordered by stage then time in stage (RF-05)."""
    raise NotImplementedError("TEE-58")


def card_history(*, card_id: UUID) -> QuerySet[StageHistory]:
    raise NotImplementedError("TEE-58")


def due_follow_ups(*, owner_id: UUID | None = None) -> QuerySet[FollowUp]:
    """Open follow-ups by due date, for the dashboard (RF-20) and the board."""
    raise NotImplementedError("TEE-58")


def active_services() -> QuerySet[ClinicService]:
    return ClinicService.objects.filter(is_active=True).order_by("label")


def get_card(*, card_id: UUID) -> JourneyCard:
    return get_object_or_404(JourneyCard, id=card_id)


def contact_notes(*, contact_id: UUID) -> QuerySet[Note]:
    return Note.objects.filter(contact_id=contact_id).order_by("-created_at")


def get_follow_up(*, follow_up_id: UUID) -> FollowUp:
    return get_object_or_404(FollowUp, id=follow_up_id)
