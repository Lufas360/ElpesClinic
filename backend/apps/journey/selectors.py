from datetime import datetime
from uuid import UUID

from django.db.models import Case, Q, QuerySet, Subquery, When
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404

from apps.contacts.models import Contact
from apps.contacts.selectors import last_activity, private_contact_fields, survivor
from apps.messaging.selectors import latest_conversation

from .models import ClinicService, FollowUp, JourneyCard, JourneyStage, Note, StageHistory

STAGE_POSITION = Case(
    *(When(stage=stage, then=position) for position, stage in enumerate(JourneyStage.values))
)

PRIVATE = private_contact_fields(path="contact")


def _cards() -> QuerySet[JourneyCard]:
    return (
        JourneyCard.objects.select_related("contact", "service_of_interest", "owner")
        .defer(*PRIVATE)
        .annotate(
            last_activity=last_activity(contact="contact_id"),
            conversation=latest_conversation(contact="contact"),
        )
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
    """Every step of the person a card is about, newest first. After a merge both cards show the
    same: the steps of all their contacts."""
    contact = Coalesce("contact__merged_into", "contact")
    stayed = Subquery(JourneyCard.objects.filter(pk=card_id).values(stayed=contact))
    return (
        StageHistory.objects.filter(Q(card__contact=stayed) | Q(card__contact__merged_into=stayed))
        .select_related("actor")
        .order_by("-occurred_at", "-card_version", "id")
    )


def last_step(*, card: JourneyCard) -> datetime:
    """When the person last moved on the board. A merge moves a card, not the person."""
    steps = card_history(card_id=card.id).exclude(source=StageHistory.Source.MERGE)
    return steps.values_list("occurred_at", flat=True).first() or card.stage_entered_at


def _tasks() -> QuerySet[FollowUp]:
    return FollowUp.objects.select_related("contact", "owner").defer(*PRIVATE)


def due_follow_ups(
    *, owner_id: UUID | None = None, contact_id: UUID | None = None
) -> QuerySet[FollowUp]:
    """Open follow-ups by due date, for the dashboard (RF-20), the board and one contact."""
    tasks = _tasks().filter(
        state=FollowUp.State.OPEN,
        contact__anonymized_at__isnull=True,
        contact__merged_into__isnull=True,
    )
    if owner_id is not None:
        tasks = tasks.filter(owner_id=owner_id)
    if contact_id is not None:
        tasks = tasks.filter(contact_id=survivor(contact_id=contact_id))
    return tasks.order_by("due_at", "id")


def active_services() -> QuerySet[ClinicService]:
    return ClinicService.objects.filter(is_active=True).order_by("label")


def get_card(*, card_id: UUID) -> JourneyCard:
    return get_object_or_404(_cards(), id=card_id)


def get_contact_card(*, contact_id: UUID) -> JourneyCard:
    return get_object_or_404(_cards(), contact_id=contact_id)


def contact_notes(*, contact_id: UUID) -> QuerySet[Note]:
    """One contact's notes, newest first; an unknown contact is a 404, not an empty list."""
    get_object_or_404(Contact.objects.only("id"), pk=contact_id)
    notes = Note.objects.filter(contact_id=survivor(contact_id=contact_id))
    return notes.select_related("author").order_by("-created_at", "-id")


def get_follow_up(*, follow_up_id: UUID) -> FollowUp:
    return get_object_or_404(_tasks(), id=follow_up_id)
