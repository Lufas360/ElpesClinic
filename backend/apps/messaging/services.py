"""Inbox writes (RF-12–RF-14, RNF-03, R-PROVIDER-WRITES, R-SECURITY)."""

import hashlib
import json
import uuid
from datetime import datetime, timedelta
from uuid import UUID

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import F
from django.http import Http404
from django.utils import timezone
from rest_framework.exceptions import ParseError

from apps.accounts.models import User
from apps.contacts.models import ConsentRecord
from apps.contacts.selectors import find_by_phone, get_contact, has_opted_out
from apps.core.errors import ConflictError, DomainError
from apps.core.models import AuditEvent
from apps.core.services import record_audit
from apps.integrations import providers
from apps.integrations.errors import ProviderError, ProviderUnavailable
from apps.integrations.meta import (
    CUSTOMER_WINDOW,
    InboundMessage,
    StatusUpdate,
    verify_signature,
)
from apps.scheduling.models import Appointment

from .models import (
    ChannelAccount,
    ChannelIdentity,
    Conversation,
    Message,
    MessageEvent,
    Provider,
    WebhookDelivery,
)

# Webhook sources whose payloads this app parses today; lead forms stay RECEIVED until TEE-29.
PARSED_SOURCES = {
    WebhookDelivery.Source.META_WHATSAPP: Provider.WHATSAPP,
    WebhookDelivery.Source.META_INSTAGRAM: Provider.INSTAGRAM,
    WebhookDelivery.Source.META_MESSENGER: Provider.MESSENGER,
}
STATUS_RANK = {"PENDING": 0, "SENT": 1, "DELIVERED": 2, "READ": 3}


@transaction.atomic
def store_webhook(
    *, provider: WebhookDelivery.Source, body: bytes, signature: str | None
) -> WebhookDelivery | None:
    """Verify the signature over the exact raw bytes, then store the delivery once per body
    (Meta retries resend the same bytes). Returns None when the signature is invalid, before
    anything is parsed or stored. Processing is a task."""
    if not verify_signature(body=body, header=signature, app_secret=settings.META_APP_SECRET):
        return None
    try:
        payload = json.loads(body)
    except ValueError as error:
        raise ParseError("O corpo do webhook não é JSON.") from error
    if not isinstance(payload, dict):
        raise ParseError("O corpo do webhook tem de ser um objeto JSON.")
    delivery, created = WebhookDelivery.objects.get_or_create(
        provider=provider,
        dedupe_key=hashlib.sha256(body).hexdigest(),
        defaults={"payload": payload},
    )
    if created:
        from .tasks import process_webhook as task  # tasks import services

        # The database task backend queues in this transaction: stored means queued.
        task.enqueue(str(delivery.id))
    return delivery


def process_webhook(*, delivery: WebhookDelivery) -> WebhookDelivery:
    """Turn a stored delivery into identities, conversations, messages and events, once.
    One locked transaction per delivery: a failure rolls it all back and marks it FAILED for
    replay, and replays are safe because messages and events are unique by provider ID. Events
    for an unknown or inactive channel account are dropped. Unknown senders get an UNLINKED (or
    NEEDS_REVIEW) identity; nothing is linked to a contact automatically."""
    try:
        with transaction.atomic():
            delivery = WebhookDelivery.objects.select_for_update().get(id=delivery.id)
            if (
                delivery.state in {"PROCESSED", "IGNORED"}
                or delivery.provider not in PARSED_SOURCES
            ):
                return delivery
            parsed, applied = _apply(delivery)
            if applied:
                return _finish(delivery, WebhookDelivery.State.PROCESSED)
            code = "unknown_account" if parsed else "no_events"
            return _finish(delivery, WebhookDelivery.State.IGNORED, error_code=code)
    except Exception as error:
        delivery.refresh_from_db()
        _finish(delivery, WebhookDelivery.State.FAILED, error_code=type(error).__name__)
        raise


def _apply(delivery: WebhookDelivery) -> tuple[int, int]:
    """Returns how many events were parsed and how many matched an account."""
    channel_provider = PARSED_SOURCES[delivery.provider]
    accounts = {
        a.external_account_id: a
        for a in ChannelAccount.objects.filter(provider=channel_provider, is_active=True)
    }
    events = providers.messaging().parse_webhook(delivery.payload or {}, provider=channel_provider)
    # Lock referenced accounts in deterministic ID order so overlapping multi-account batches
    # never deadlock during status reconciliation.
    matched_ids = sorted({accounts[e.account_id].id for e in events if e.account_id in accounts})
    if matched_ids:
        list(ChannelAccount.objects.select_for_update().filter(id__in=matched_ids).order_by("id"))
    applied = 0
    for event in events:
        account = accounts.get(event.account_id)
        if account is None:
            continue
        if isinstance(event, InboundMessage):
            _receive(account=account, event=event)
        else:
            _record_status(account=account, event=event)
        applied += 1
    return len(events), applied


def _finish(delivery, state, error_code=None):
    delivery.state, delivery.error_code = state, error_code
    delivery.attempts += 1
    delivery.processed_at = timezone.now()
    delivery.save(update_fields=["state", "error_code", "attempts", "processed_at"])
    return delivery


def _receive(*, account: ChannelAccount, event: InboundMessage) -> None:
    identity, created = ChannelIdentity.objects.get_or_create(
        channel_account=account,
        external_identity_id=event.sender_id,
        defaults={"display_handle": event.sender_name},
    )
    if created:
        classify_identity(identity=identity)
    conversation, _ = Conversation.objects.get_or_create(channel_identity=identity)
    if Message.objects.filter(
        channel_account=account, provider_message_id=event.provider_message_id
    ).exists():
        return  # a replay, or the echo of a message we sent
    try:
        with transaction.atomic():
            Message.objects.create(
                conversation=conversation,
                channel_account=account,
                direction=Message.Direction.INBOUND,
                kind=event.kind,
                body=event.body,
                media=event.media,
                state=Message.State.RECEIVED,
                provider_message_id=event.provider_message_id,
                sent_at=event.sent_at,
            )
    except IntegrityError:
        if Message.objects.filter(
            channel_account=account, provider_message_id=event.provider_message_id
        ).exists():
            return  # another delivery carrying the same message won the race
        raise
    conversation = Conversation.objects.select_for_update().get(id=conversation.id)
    conversation.unread_count += 1
    if not conversation.last_message_at or event.sent_at >= conversation.last_message_at:
        conversation.waiting_on = Conversation.WaitingOn.CLINIC  # a late message changes nothing
    conversation.last_message_at = max(filter(None, [conversation.last_message_at, event.sent_at]))
    conversation.last_inbound_at = max(filter(None, [conversation.last_inbound_at, event.sent_at]))
    conversation.save()


def _status_event_key(provider_message_id: str, event_type: str) -> str:
    raw = f"{provider_message_id}:{event_type}"
    if len(raw) <= 200:
        return raw
    digest = hashlib.sha256(provider_message_id.encode("utf-8", "replace")).hexdigest()
    return f"sha256:{digest}:{event_type}"


def _record_status(*, account: ChannelAccount, event: StatusUpdate) -> None:
    """Store the event once and move the message forward only: SENT → DELIVERED → READ, and
    FAILED only before delivery. Events for messages not matched yet are kept unmatched; if the
    callback carries `request_key` (`biz_opaque_callback_data` or Send API `metadata`), reconcile
    an ambiguous PENDING send whose response was lost (R-PROVIDER-WRITES)."""
    # Serialize provider-ID binding and unmatched-event lookup per account.
    ChannelAccount.objects.select_for_update().get(id=account.id)
    if event.watermark is not None and event.sender_id is not None and event.event_type == "READ":
        messages = Message.objects.filter(
            channel_account=account,
            conversation__channel_identity__external_identity_id=event.sender_id,
            direction=Message.Direction.OUTBOUND,
            state__in=[Message.State.SENT, Message.State.DELIVERED],
            sent_at__lte=event.watermark,
            provider_message_id__isnull=False,
        )
        for msg in messages:
            _, created = MessageEvent.objects.get_or_create(
                channel_account=account,
                event_key=_status_event_key(msg.provider_message_id, Message.State.READ),
                defaults={
                    "message": msg,
                    "provider_message_id": msg.provider_message_id,
                    "event_type": Message.State.READ,
                    "error_code": None,
                    "occurred_at": event.occurred_at,
                },
            )
            if created:
                _advance_message_state(message=msg, event_type=Message.State.READ, error_code=None)
        return
    message = Message.objects.filter(
        channel_account=account,
        provider_message_id=event.provider_message_id,
        direction=Message.Direction.OUTBOUND,
    ).first()
    reconciled = False
    if message is None and event.request_key is not None:
        message = Message.objects.filter(
            channel_account=account,
            client_request_key=event.request_key,
            direction=Message.Direction.OUTBOUND,
            provider_message_id__isnull=True,
        ).first()
        if message is not None:
            Message.objects.filter(id=message.id, provider_message_id__isnull=True).update(
                provider_message_id=event.provider_message_id
            )
            message.refresh_from_db()
            reconciled = True
    _, created = MessageEvent.objects.get_or_create(
        channel_account=account,
        event_key=_status_event_key(event.provider_message_id, event.event_type),
        defaults={
            "message": message,
            "provider_message_id": event.provider_message_id,
            "event_type": event.event_type,
            "error_code": event.error_code,
            "occurred_at": event.occurred_at,
        },
    )
    if reconciled and message:
        early = MessageEvent.objects.filter(
            channel_account=account,
            provider_message_id=event.provider_message_id,
            message__isnull=True,
        )
        for prior in early.order_by("occurred_at"):
            _advance_message_state(
                message=message, event_type=prior.event_type, error_code=prior.error_code
            )
        early.update(message=message)
    if created and message:
        _advance_message_state(
            message=message, event_type=event.event_type, error_code=event.error_code
        )
    if reconciled and message:
        message.refresh_from_db()
        if message.state in {Message.State.SENT, Message.State.DELIVERED, Message.State.READ}:
            Message.objects.filter(id=message.id).update(error_code=None)
            conversation = Conversation.objects.select_for_update().get(id=message.conversation_id)
            if not conversation.last_inbound_at or conversation.last_inbound_at <= message.sent_at:
                conversation.waiting_on = Conversation.WaitingOn.CONTACT
            conversation.last_message_at = max(
                filter(None, [conversation.last_message_at, message.sent_at])
            )
            conversation.save()


def _advance_message_state(*, message: Message, event_type: str, error_code: str | None) -> None:
    if event_type == Message.State.FAILED:
        earlier = ["PENDING", "SENT"]
        changes = {"state": Message.State.FAILED, "error_code": error_code}
    else:
        earlier = [s for s, rank in STATUS_RANK.items() if rank < STATUS_RANK[event_type]]
        changes = {"state": event_type}
    Message.objects.filter(id=message.id, state__in=earlier).update(**changes)
    Message.objects.filter(id=message.id, provider_confirmed_at__isnull=True).exclude(
        state=Message.State.FAILED
    ).update(provider_confirmed_at=timezone.now())


def check_reply(*, conversation: Conversation, now: datetime, template: bool = False) -> None:
    """Whether staff may message this conversation now (TEE-19). Opted-out contacts are refused
    first, whatever the window. Free text needs the customer's last message to be less than 24
    hours old; at exactly 24 hours the window is closed and only an approved template may go."""
    identity = conversation.channel_identity
    if identity.contact_id and has_opted_out(
        contact_id=identity.contact_id, purpose=ConsentRecord.Purpose.MESSAGING
    ):
        raise DomainError(
            {"code": "opted_out", "message": "Este contacto pediu para não receber mensagens."}
        )
    last_inbound = conversation.last_inbound_at
    if not template and (last_inbound is None or now - last_inbound >= CUSTOMER_WINDOW):
        raise DomainError(
            {
                "code": "template_required",
                "message": "Passaram 24 horas desde a última mensagem do contacto. "
                "Só é possível enviar um modelo aprovado.",
            }
        )


def send_message(
    *, conversation: Conversation, body: str, client_request_key: uuid.UUID, actor: User
) -> Message:
    """Save PENDING, send through the provider, then SENT or FAILED (R-PROVIDER-WRITES).

    The same key with the same text returns the same message; with other text or another
    conversation it is a 409. An ambiguous provider failure leaves the message PENDING with
    `provider_unavailable`. Providers without server-side deduplication (such as Meta's Graph
    API) claim the PENDING row atomically in Postgres before posting and never re-POST after an
    ambiguous outcome; providers that deduplicate (FakeMessaging) allow a same-key retry. The
    conversation waits on the contact only once the send is confirmed."""
    message = Message.objects.filter(client_request_key=client_request_key).first()
    retry = message is not None
    if not retry:
        check_reply(conversation=conversation, now=timezone.now())
        try:
            with transaction.atomic():
                message = Message.objects.create(
                    conversation=conversation,
                    channel_account=conversation.channel_identity.channel_account,
                    direction=Message.Direction.OUTBOUND,
                    body=body,
                    state=Message.State.PENDING,
                    client_request_key=client_request_key,
                    sent_by=actor,
                )
        except IntegrityError:  # the same key arrived concurrently
            message = Message.objects.get(client_request_key=client_request_key)
    if message.conversation_id != conversation.id or message.body != body:
        raise ConflictError()
    if message.state != Message.State.PENDING:
        return message
    if retry:  # may come after an opt-out; the window was checked for the first attempt
        check_reply(conversation=conversation, now=timezone.now(), template=True)
    return _deliver(message=message, conversation=conversation)


def _deliver(*, message: Message, conversation: Conversation) -> Message:
    identity = conversation.channel_identity
    provider = providers.messaging()
    if not getattr(provider, "supports_idempotent_retry", False):
        if message.error_code == "provider_unreachable":
            check_reply(conversation=conversation, now=timezone.now())
            claimed = Message.objects.filter(
                id=message.id,
                state=Message.State.PENDING,
                error_code="provider_unreachable",
            ).update(error_code="dispatching", sent_at=timezone.now())
            if claimed:
                message.refresh_from_db()
        else:
            claimed = Message.objects.filter(
                id=message.id, state=Message.State.PENDING, error_code__isnull=True
            ).update(error_code="dispatching", sent_at=timezone.now())
            if claimed:
                message.refresh_from_db()
        if not claimed:
            message.refresh_from_db()
            return message
    try:
        sent = provider.send_text(
            account_id=identity.channel_account.external_account_id,
            recipient_id=identity.external_identity_id,
            body=message.body,
            request_key=message.client_request_key,
            last_inbound_at=conversation.last_inbound_at,
            provider=identity.channel_account.provider,
        )
    except ProviderUnavailable as error:
        code = error.code if getattr(error, "dispatched", True) else "provider_unreachable"
        Message.objects.filter(id=message.id, state=Message.State.PENDING).update(error_code=code)
        message.refresh_from_db()
        return message
    except ProviderError as error:
        Message.objects.filter(id=message.id, state=Message.State.PENDING).update(
            state=Message.State.FAILED, error_code=error.code
        )
        message.refresh_from_db()
        return message
    with transaction.atomic():
        ChannelAccount.objects.select_for_update().get(id=message.channel_account_id)
        Message.objects.filter(id=message.id, state=Message.State.PENDING).update(
            state=Message.State.SENT,
            provider_message_id=sent.provider_message_id,
            provider_confirmed_at=timezone.now(),
            error_code=None,
        )
        message.refresh_from_db()
        early = MessageEvent.objects.filter(
            channel_account=message.channel_account,
            provider_message_id=sent.provider_message_id,
            message__isnull=True,
        )
        for event in early.order_by("occurred_at"):
            _advance_message_state(
                message=message, event_type=event.event_type, error_code=event.error_code
            )
        early.update(message=message)
        message.refresh_from_db()
        if message.state in {Message.State.SENT, Message.State.DELIVERED, Message.State.READ}:
            conversation = Conversation.objects.select_for_update().get(id=conversation.id)
            if not conversation.last_inbound_at or conversation.last_inbound_at <= message.sent_at:
                conversation.waiting_on = (
                    Conversation.WaitingOn.CONTACT
                )  # unless they already replied
            conversation.last_message_at = max(
                filter(None, [conversation.last_message_at, message.sent_at])
            )
            conversation.save()
    message.refresh_from_db()
    return message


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
    """Reset the shared unread count when staff open the conversation. Idempotent."""
    Conversation.objects.filter(id=conversation.id).update(
        unread_count=0, updated_at=timezone.now()
    )
    conversation.refresh_from_db()
    return conversation


@transaction.atomic
def classify_reply(
    *, message: Message, appointment_id: UUID, reply: Message.AppointmentReply, actor: User
) -> Message:
    """Staff tag an inbound reply as a confirmation or change request (RF-14).
    Only shared clinic appointments may be linked in the shared inbox (R-SECURITY).
    Never edits the appointment state or journey stage (R-STATE-STAGE)."""
    message = (
        Message.objects.select_for_update()
        .select_related("conversation__channel_identity")
        .get(id=message.id)
    )
    if message.direction != Message.Direction.INBOUND:
        raise DomainError(
            {
                "code": "not_inbound",
                "message": "Só é possível classificar mensagens recebidas do contacto.",
            }
        )
    appointment = Appointment.objects.filter(id=appointment_id, calendar__isnull=False).first()
    if appointment is None:
        raise Http404("Consulta não encontrada.")
    linked_contact_id = message.conversation.channel_identity.contact_id
    if linked_contact_id is not None and appointment.contact_id != linked_contact_id:
        raise DomainError(
            {
                "code": "contact_mismatch",
                "message": "A consulta pertence a outro contacto.",
            }
        )
    before = (
        str(message.appointment_id) if message.appointment_id else None,
        message.appointment_reply,
    )
    message.appointment = appointment
    message.appointment_reply = reply
    message.save(update_fields=["appointment", "appointment_reply", "updated_at"])
    record_audit(
        actor=actor,
        action=AuditEvent.Action.UPDATE,
        entity=message,
        changes={
            "appointment": [before[0], str(appointment.id)],
            "appointment_reply": [before[1], message.appointment_reply],
        },
    )
    return message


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
