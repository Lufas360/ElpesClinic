"""Inbox writes (RF-12–RF-14, RNF-03, R-PROVIDER-WRITES, R-SECURITY)."""

import uuid
from datetime import datetime, timedelta
from uuid import UUID

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from apps.accounts.models import User
from apps.contacts.selectors import find_by_phone, get_contact
from apps.core.errors import ConflictError, DomainError
from apps.core.models import AuditEvent
from apps.core.services import record_audit

from .models import ChannelIdentity, Conversation, Message, Provider, WebhookDelivery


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


def classify_identity(*, identity: ChannelIdentity) -> ChannelIdentity:
    """A new identity whose WhatsApp number matches existing contacts waits for staff review
    (NEEDS_REVIEW); otherwise it stays UNLINKED. Never links automatically (TEE-8, RF-04)."""
    if identity.link_state != ChannelIdentity.LinkState.UNLINKED:
        return identity
    if identity.channel_account.provider != Provider.WHATSAPP:
        return identity
    if find_by_phone(phone=f"+{identity.external_identity_id.lstrip('+')}").exists():
        ChannelIdentity.objects.filter(id=identity.id, version=identity.version).update(
            link_state=ChannelIdentity.LinkState.NEEDS_REVIEW,
            version=F("version") + 1,
            updated_at=timezone.now(),
        )
        identity.refresh_from_db()
    return identity


@transaction.atomic
def link_identity(
    *,
    identity: ChannelIdentity,
    contact_id: UUID,
    expected_version: int,
    actor: User,
    ip_address: str | None = None,
) -> ChannelIdentity:
    """Staff link (or relink) an identity to a contact (TEE-8). Compare-and-swap on version;
    the conversation and its messages stay where they are. Audited as LINK."""
    contact = get_contact(contact_id=contact_id)
    if contact.anonymized_at or contact.merged_into_id:
        raise DomainError(
            {"code": "contact_unavailable", "message": "Este contacto já não pode ser ligado."}
        )
    return _set_link(
        identity=identity,
        expected_version=expected_version,
        contact=contact,
        state=ChannelIdentity.LinkState.LINKED,
        action=AuditEvent.Action.LINK,
        actor=actor,
        ip_address=ip_address,
    )


@transaction.atomic
def unlink_identity(
    *,
    identity: ChannelIdentity,
    expected_version: int,
    actor: User,
    ip_address: str | None = None,
) -> ChannelIdentity:
    """Remove the link of a LINKED identity; it goes back to UNLINKED. Compare-and-swap;
    audited as UNLINK."""
    return _set_link(
        identity=identity,
        expected_version=expected_version,
        contact=None,
        state=ChannelIdentity.LinkState.UNLINKED,
        action=AuditEvent.Action.UNLINK,
        actor=actor,
        ip_address=ip_address,
    )


def _set_link(*, identity, expected_version, contact, state, action, actor, ip_address):
    # Lock the row and compare its version, so the audited "before" is the state replaced.
    identity = ChannelIdentity.objects.select_for_update().get(id=identity.id)
    if identity.version != expected_version:
        raise ConflictError()
    if contact is None and identity.link_state != ChannelIdentity.LinkState.LINKED:
        raise DomainError({"code": "not_linked", "message": "Esta identidade não está ligada."})
    before = (identity.link_state, str(identity.contact_id) if identity.contact_id else None)
    identity.contact = contact
    identity.link_state = state
    identity.linked_by = actor if contact else None
    identity.linked_at = timezone.now() if contact else None
    identity.version += 1
    identity.save()
    record_audit(
        actor=actor,
        action=action,
        entity=identity,
        changes={
            "link_state": [before[0], identity.link_state],
            "contact": [before[1], str(contact.id) if contact else None],
        },
        ip_address=ip_address,
    )
    return identity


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
