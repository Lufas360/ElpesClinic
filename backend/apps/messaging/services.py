"""Inbox writes (RF-12–RF-14, RNF-03, R-PROVIDER-WRITES, R-SECURITY)."""

import uuid
from datetime import datetime, timedelta
from uuid import UUID

from apps.accounts.models import User

from .models import ChannelIdentity, Conversation, Message, WebhookDelivery


def store_webhook(
    *, provider: WebhookDelivery.Source, body: bytes, signature: str | None
) -> WebhookDelivery | None:
    """Verify the signature (apps.integrations.meta.verify_signature) and store the delivery
    once per dedupe key. Returns None when the signature is invalid. Processing is a task."""
    raise NotImplementedError("TEE-57")


def process_webhook(*, delivery: WebhookDelivery) -> WebhookDelivery:
    """Turn a stored delivery into identities, conversations, messages and events, once.
    Unknown senders get an UNLINKED identity; nothing is linked to a contact automatically."""
    raise NotImplementedError("TEE-57")


def send_message(
    *, conversation: Conversation, body: str, client_request_key: uuid.UUID, actor: User
) -> Message:
    """Save PENDING, send through the provider, then SENT or FAILED. A retry with the same key
    returns the same message (R-PROVIDER-WRITES)."""
    raise NotImplementedError("TEE-57")


def link_identity(
    *, identity: ChannelIdentity, contact_id: UUID, expected_version: int, actor: User
) -> ChannelIdentity:
    """Staff link an identity to a contact (TEE-8). Audited as LINK."""
    raise NotImplementedError("TEE-57")


def unlink_identity(
    *, identity: ChannelIdentity, expected_version: int, actor: User
) -> ChannelIdentity:
    """Remove the link; the identity goes back to UNLINKED. Audited as UNLINK."""
    raise NotImplementedError("TEE-57")


def mark_read(*, conversation: Conversation, actor: User) -> Conversation:
    """Reset the shared unread count when staff open the conversation."""
    raise NotImplementedError("TEE-57")


def classify_reply(
    *, message: Message, appointment_id: UUID, reply: Message.AppointmentReply, actor: User
) -> Message:
    """Staff tag a reply as a confirmation or change request (RF-14). Never edits the agenda."""
    raise NotImplementedError("TEE-57")


PAYLOAD_RETENTION = timedelta(days=30)


def purge_webhook_payloads(*, now: datetime) -> int:
    """Drop processed payloads 30 days after processing (data-model.md, WebhookDelivery)."""
    cutoff = now - PAYLOAD_RETENTION
    finished = WebhookDelivery.objects.filter(
        state__in=["PROCESSED", "IGNORED"], processed_at__lt=cutoff, payload__isnull=False
    )
    return finished.update(payload=None)


def process_stored_webhook(*, delivery_id: uuid.UUID) -> WebhookDelivery:
    """Load a stored delivery and process it (the webhook task's entry point)."""
    return process_webhook(delivery=WebhookDelivery.objects.get(id=delivery_id))
