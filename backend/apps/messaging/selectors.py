from uuid import UUID

from django.db.models import F, OuterRef, QuerySet, Subquery
from django.shortcuts import get_object_or_404

from .models import ChannelIdentity, Conversation, Message


def inbox(
    *, state: str = "OPEN", provider: str | None = None, unread_only: bool = False
) -> QuerySet[Conversation]:
    """Conversations for the Mensagens screen (RF-12), most recent activity first with the id
    as tie-breaker. Filters combine with AND."""
    conversations = Conversation.objects.filter(state=state)
    if provider:
        conversations = conversations.filter(channel_identity__channel_account__provider=provider)
    if unread_only:
        conversations = conversations.filter(unread_count__gt=0)
    return _with_last_message(conversations).order_by(
        F("last_message_at").desc(nulls_last=True), "-id"
    )


def get_inbox_conversation(*, conversation_id: UUID) -> Conversation:
    """One conversation shaped like an inbox row; 404 if unknown."""
    return get_object_or_404(_with_last_message(Conversation.objects), id=conversation_id)


def _with_last_message(conversations: QuerySet[Conversation]) -> QuerySet[Conversation]:
    last = Message.objects.filter(conversation=OuterRef("pk")).order_by("-sent_at", "-id")
    return conversations.select_related(
        "channel_identity__channel_account", "channel_identity__contact"
    ).annotate(
        **{
            f"last_{field}": Subquery(last.values(field)[:1])
            for field in ("body", "kind", "direction", "state")
        }
    )


def conversation_messages(*, conversation_id: UUID) -> QuerySet[Message]:
    """One conversation's messages, newest first so page 1 is the latest; 404 if unknown."""
    conversation = get_conversation(conversation_id=conversation_id)
    return conversation.messages.order_by("-sent_at", "-id")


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
