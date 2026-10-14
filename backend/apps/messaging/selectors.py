from uuid import UUID

from django.db.models import QuerySet

from .models import ChannelIdentity, Message


def inbox(
    *, state: str = "OPEN", provider: str | None = None, unread_only: bool = False
) -> QuerySet:
    """Conversations for the Mensagens screen, newest first (RF-12)."""
    raise NotImplementedError("TEE-57")


def conversation_messages(*, conversation_id: UUID) -> QuerySet[Message]:
    raise NotImplementedError("TEE-57")


def identities_to_review() -> QuerySet[ChannelIdentity]:
    raise NotImplementedError("TEE-57")


def unread_count() -> int:
    """For the sidebar badge."""
    raise NotImplementedError("TEE-57")
