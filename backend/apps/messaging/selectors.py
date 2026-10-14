from uuid import UUID

from django.db.models import QuerySet
from django.shortcuts import get_object_or_404

from .models import ChannelIdentity, Conversation, Message


def inbox(
    *, state: str = "OPEN", provider: str | None = None, unread_only: bool = False
) -> QuerySet[Conversation]:
    """Conversations for the Mensagens screen, newest first (RF-12)."""
    raise NotImplementedError("TEE-57")


def conversation_messages(*, conversation_id: UUID) -> QuerySet[Message]:
    raise NotImplementedError("TEE-57")


def identities_to_review() -> QuerySet[ChannelIdentity]:
    """Identities waiting for a staff decision (TEE-8), oldest first."""
    return (
        ChannelIdentity.objects.filter(link_state=ChannelIdentity.LinkState.NEEDS_REVIEW)
        .select_related("channel_account")
        .order_by("created_at", "id")
    )


def unread_count() -> int:
    """For the sidebar badge."""
    raise NotImplementedError("TEE-57")


def get_conversation(*, conversation_id: UUID) -> Conversation:
    return get_object_or_404(Conversation, id=conversation_id)


def get_identity(*, identity_id: UUID) -> ChannelIdentity:
    return get_object_or_404(ChannelIdentity, id=identity_id)


def get_message(*, message_id: UUID) -> Message:
    return get_object_or_404(Message, id=message_id)
