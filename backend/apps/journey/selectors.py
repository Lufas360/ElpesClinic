from uuid import UUID

from django.db.models import QuerySet

from .models import ClinicService, FollowUp, JourneyCard, StageHistory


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
