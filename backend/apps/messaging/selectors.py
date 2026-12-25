from uuid import UUID

from django.db.models import (
    BooleanField,
    Case,
    Count,
    F,
    OuterRef,
    Q,
    QuerySet,
    Subquery,
    Value,
    When,
)
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404

from apps.contacts.selectors import private_contact_fields
from apps.scheduling.models import NotificationJob

from .models import ChannelIdentity, Conversation, Message

LATEST_FIRST = (F("last_message_at").desc(nulls_last=True), "-id")


def inbox(
    *,
    state: str = "OPEN",
    provider: str | None = None,
    unread_only: bool = False,
    first: UUID | None = None,
) -> QuerySet[Conversation]:
    """Conversations for the Mensagens screen (RF-12), most recent activity first with the id
    as tie-breaker. Filters combine with AND. `first` leads the others whatever the filters."""
    conversations = Conversation.objects.filter(state=state)
    if provider:
        conversations = conversations.filter(channel_identity__channel_account__provider=provider)
    if unread_only:
        conversations = conversations.filter(unread_count__gt=0)
    leads = []
    if first:
        conversations |= Conversation.objects.filter(pk=first)
        leads = [Case(When(pk=first, then=0), default=1)]
    return _with_last_message(conversations).order_by(*leads, *LATEST_FIRST)


def contact_conversations(*, contact_id: UUID) -> QuerySet[Conversation]:
    """The conversations linked to one contact, shaped and ordered like the inbox."""
    conversations = Conversation.objects.filter(channel_identity__contact_id=contact_id)
    return _with_last_message(conversations).order_by(*LATEST_FIRST)


def latest_conversation(*, contact: str) -> Subquery:
    """For rows about a `contact`: their conversation where something was said last."""
    conversations = Conversation.objects.filter(channel_identity__contact=OuterRef(contact))
    return Subquery(conversations.order_by(*LATEST_FIRST).values("pk")[:1])


def get_inbox_conversation(*, conversation_id: UUID) -> Conversation:
    """One conversation shaped like an inbox row; 404 if unknown."""
    return get_object_or_404(_with_last_message(Conversation.objects), id=conversation_id)


def _with_last_message(conversations: QuerySet[Conversation]) -> QuerySet[Conversation]:
    last = Message.objects.filter(conversation=OuterRef("pk")).order_by("-sent_at", "-id")
    return (
        conversations.select_related(
            "assigned_to", "channel_identity__channel_account", "channel_identity__contact"
        )
        .defer(*private_contact_fields(path="channel_identity__contact"))
        .annotate(
            **{
                f"last_{field}": Subquery(last.values(field)[:1])
                for field in ("body", "kind", "direction", "state")
            }
        )
    )


def conversation_messages(*, conversation_id: UUID) -> QuerySet[Message]:
    """One conversation's messages, newest first so page 1 is the latest; 404 if unknown."""
    conversation = get_conversation(conversation_id=conversation_id)
    return conversation.messages.select_related("follow_up_source__task").order_by(
        "-sent_at", "-id"
    )


def identities_to_review() -> QuerySet[ChannelIdentity]:
    """Identities waiting for a staff decision (TEE-8), oldest first."""
    return (
        ChannelIdentity.objects.filter(link_state=ChannelIdentity.LinkState.NEEDS_REVIEW)
        .select_related("channel_account")
        .order_by("created_at", "id")
    )


def unread_count() -> int:
    """For the sidebar badge: open conversations with something unread."""
    return Conversation.objects.filter(state=Conversation.State.OPEN, unread_count__gt=0).count()


def get_conversation(*, conversation_id: UUID) -> Conversation:
    return get_object_or_404(Conversation, id=conversation_id)


def get_identity(*, identity_id: UUID) -> ChannelIdentity:
    return get_object_or_404(ChannelIdentity, id=identity_id)


def get_message(*, message_id: UUID) -> Message:
    return get_object_or_404(Message, id=message_id)


def _shared_notifications():
    """Shared clinic work only; do not disclose private or forgotten contact records."""
    return NotificationJob.objects.filter(
        appointment__calendar__isnull=False,
        appointment__contact__anonymized_at__isnull=True,
        appointment__contact__merged_into__isnull=True,
    )


def _attention_notifications():
    return _shared_notifications().filter(
        Q(state="UNKNOWN")
        | Q(state="FAILED", follow_up_source__task__isnull=True)
        | Q(follow_up_source__task__state="OPEN")
        | Q(follow_up_source__isnull=False, follow_up_source__task__isnull=True)
    )


def _personal_attention(*, user):
    return ~Q(state="UNKNOWN") & Q(
        follow_up_source__task__owner_id=user.id, follow_up_source__task__owner__is_active=True
    )


def notification_attention(*, user, scope: str = "TEAM") -> QuerySet[NotificationJob]:
    rows = _attention_notifications()
    if scope == "MINE":
        rows = rows.filter(_personal_attention(user=user))
    return _attention_projection(rows, user=user)


def _attention_projection(rows, *, user):
    return (
        rows.select_related(
            "appointment__contact",
            "follow_up_source__task__owner",
        )
        .defer(*private_contact_fields(path="appointment__contact"))
        .annotate(
            attention_due_at=Coalesce("follow_up_source__task__due_at", "follow_up_source__due_at"),
            attention_mine=Case(
                When(_personal_attention(user=user), then=Value(True)),
                default=Value(False),
                output_field=BooleanField(),
            ),
        )
        .order_by(F("attention_due_at").asc(nulls_last=True), "id")
    )


def notification_attention_counts(*, user) -> dict:
    return _attention_notifications().aggregate(
        team_count=Count("id"),
        mine_count=Count("id", filter=_personal_attention(user=user)),
    )


def get_notification_for_recheck(*, job_id: UUID, user) -> NotificationJob:
    """Existence/privacy is independent of task eligibility (400), which the command rechecks."""
    return get_object_or_404(_attention_projection(_shared_notifications(), user=user), id=job_id)
