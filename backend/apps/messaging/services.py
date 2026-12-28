"""Inbox writes (RF-12–RF-14, RNF-03, R-PROVIDER-WRITES, R-SECURITY)."""

import hashlib
import json
import uuid
from datetime import datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import F, Q
from django.utils import timezone
from rest_framework.exceptions import NotFound, ParseError, PermissionDenied, ValidationError

from apps.accounts.models import User
from apps.contacts.models import ConsentRecord, Contact, LeadSource
from apps.contacts.normalize import normalize_phone
from apps.contacts.selectors import (
    find_by_phone,
    get_contact,
    has_opted_out,
    has_reminder_opt_out,
    private_contact_fields,
)
from apps.contacts.services import create_contact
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
from apps.journey.models import FollowUp
from apps.journey.services import create_follow_up, create_system_follow_up
from apps.scheduling.models import Appointment, AppointmentState, NotificationJob, SyncState
from apps.scheduling.selectors import get_appointment

from .models import (
    ChannelAccount,
    ChannelIdentity,
    Conversation,
    Message,
    MessageEvent,
    MessageFollowUp,
    NotificationFollowUp,
    Provider,
    WebhookDelivery,
)

# Webhook sources whose payloads this app parses today; lead forms stay RECEIVED until TEE-29.
PARSED_SOURCES = {
    WebhookDelivery.Source.META_WHATSAPP: Provider.WHATSAPP,
    WebhookDelivery.Source.META_INSTAGRAM: Provider.INSTAGRAM,
    WebhookDelivery.Source.META_MESSENGER: Provider.MESSENGER,
}
STATUS_RANK = {"PENDING": 0, "UNKNOWN": 0, "SENT": 1, "DELIVERED": 2, "READ": 3}
DISPATCH_IN_PROGRESS = "dispatch_in_progress"
DISPATCH_OUTCOME_UNKNOWN = "dispatch_outcome_unknown"
INTERRUPTED_DISPATCH_GRACE = timedelta(minutes=5)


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
    events = providers.messaging(channel_provider).parse_webhook(
        delivery.payload or {}, provider=channel_provider
    )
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
    if (
        account.provider in {Provider.INSTAGRAM, Provider.MESSENGER}
        and not created
        and event.sender_name
        and identity.display_handle != event.sender_name
        and (conversation.last_inbound_at is None or event.sent_at >= conversation.last_inbound_at)
    ):
        # Provider display names are mutable presentation metadata.  Identity and conversation
        # ownership always remain keyed by the provider-scoped sender ID.  Replayed or older
        # events must not roll the current display name backward.
        ChannelIdentity.objects.filter(id=identity.id).update(display_handle=event.sender_name)
    conversation.unread_count += 1
    conversation.unread_revision += 1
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
                _queue_notification_reconciliation(message_id=msg.id)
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
    if message is not None and (created or reconciled):
        _queue_notification_reconciliation(message_id=message.id)


def _advance_message_state(*, message: Message, event_type: str, error_code: str | None) -> None:
    if event_type == Message.State.FAILED:
        earlier = ["PENDING", "UNKNOWN", "SENT"]
        changes = {"state": Message.State.FAILED, "error_code": error_code}
    else:
        earlier = [s for s, rank in STATUS_RANK.items() if rank < STATUS_RANK[event_type]]
        changes = {"state": event_type}
    Message.objects.filter(id=message.id, state__in=earlier).update(**changes)
    Message.objects.filter(id=message.id, provider_confirmed_at__isnull=True).exclude(
        state=Message.State.FAILED
    ).update(provider_confirmed_at=timezone.now())


def check_reply(*, conversation: Conversation, now: datetime, template: bool = False) -> None:
    """Apply shared consent first, then the channel-specific reply policy.

    WhatsApp free text uses its existing exclusive 24-hour rule. Instagram and Messenger mock
    adapters own their inclusive reply-window and permission decisions so the service cannot
    substitute WhatsApp policy for another channel.
    """
    identity = conversation.channel_identity
    if identity.contact_id and has_opted_out(
        contact_id=identity.contact_id, purpose=ConsentRecord.Purpose.MESSAGING
    ):
        raise DomainError(
            {"code": "opted_out", "message": "Este contacto pediu para não receber mensagens."}
        )
    if identity.channel_account.provider in {Provider.INSTAGRAM, Provider.MESSENGER}:
        return
    last_inbound = conversation.last_inbound_at
    if not template and (last_inbound is None or now - last_inbound >= CUSTOMER_WINDOW):
        raise DomainError(
            {
                "code": "template_required",
                "message": "Passaram 24 horas desde a última mensagem do contacto. "
                "Só é possível enviar um modelo aprovado.",
            }
        )


def check_reminder_consent(*, contact_id: UUID) -> bool:
    """Honor both clinic messaging and reminder-specific refusals."""
    if not Contact.objects.filter(id=contact_id).exists():
        raise ValidationError("Contacto indisponível.")
    return not has_reminder_opt_out(contact_id=contact_id)


def _configured_template_catalog():
    """Keep operator-enabled live templates separate from simulated approval."""
    if settings.INTEGRATIONS == "fake":
        return getattr(settings, "MESSAGING_MOCK_WHATSAPP_TEMPLATES", {}), "simulated_approval"
    return getattr(settings, "MESSAGING_LIVE_WHATSAPP_TEMPLATES", {}), "enabled"


def validate_template(
    *, account: ChannelAccount, template_name: str, language: str, parameters: list[str]
) -> tuple[str, ...]:
    """Fail closed on account-scoped configuration; Meta determines actual approval.

    The returned copy is immutable so the caller can persist exactly the validated payload.
    There is no default catalog and no provider or database access in this validation step.
    """
    refusal = DomainError(
        {"code": "template_not_available", "message": "O modelo ou os parâmetros não são válidos."}
    )
    if (
        account.provider != Provider.WHATSAPP
        or not account.is_active
        or not isinstance(template_name, str)
        or not 1 <= len(template_name) <= 100
        or not isinstance(language, str)
        or not 1 <= len(language) <= 20
    ):
        raise refusal
    catalog, enable_field = _configured_template_catalog()
    account_catalog = (
        catalog.get(account.external_account_id) if isinstance(catalog, dict) else None
    )
    definition = account_catalog.get(template_name) if isinstance(account_catalog, dict) else None
    if not isinstance(definition, dict):
        raise refusal
    count = definition.get("parameter_count")
    if (
        definition.get(enable_field) is not True
        or definition.get("language") != language
        or type(count) is not int
        or not 0 <= count <= 20
        or not isinstance(parameters, list)
        or len(parameters) != count
        or any(not isinstance(p, str) or not p.strip() or len(p) > 1024 for p in parameters)
    ):
        raise refusal
    return tuple(parameters)


def send_message(
    *, conversation: Conversation, body: str, client_request_key: uuid.UUID, actor: User
) -> Message:
    """Admit an owner's text reply through the shared idempotent dispatch flow."""
    return _send_outbound(
        conversation=conversation, body=body, client_request_key=client_request_key, actor=actor
    )


def send_template(
    *,
    conversation: Conversation,
    template_name: str,
    language: str,
    parameters: list[str],
    client_request_key: uuid.UUID,
    actor: User,
) -> Message:
    """Admit an owner's configured template with consent and immutable retry identity."""
    return _send_outbound(
        conversation=conversation,
        body=f"Modelo: {template_name}",
        client_request_key=client_request_key,
        actor=actor,
        template_name=template_name,
        template_payload={
            "language": language,
            "parameters": list(parameters) if isinstance(parameters, list) else parameters,
        },
    )


def _send_outbound(
    *,
    conversation: Conversation,
    body: str,
    client_request_key: uuid.UUID,
    actor: User,
    template_name: str | None = None,
    template_payload: dict | None = None,
) -> Message:
    """Save PENDING, send through the provider, then confirm the provider outcome.

    The same key with the same text returns the same message; with other text or another
    conversation it is a 409. An ambiguous provider failure leaves the message UNKNOWN with
    `provider_unavailable`, and the same key returns that recorded outcome without another
    provider call. The conversation waits on the contact only once the send is confirmed."""
    message = Message.objects.filter(client_request_key=client_request_key).first()
    request_payload = {"template_name": template_name, "template_payload": template_payload}
    retry = message is not None
    if retry:
        _check_existing_request(
            message=message, conversation=conversation, body=body, actor=actor, **request_payload
        )
    else:
        with transaction.atomic():
            # Claim/release and the admission of a brand-new reply serialize on this row.  The
            # provider call happens after this transaction, so a slow provider never blocks staff.
            conversation = (
                Conversation.objects.select_for_update()
                .select_related("channel_identity__channel_account")
                .get(id=conversation.id)
            )
            message = Message.objects.filter(client_request_key=client_request_key).first()
            retry = message is not None
            if retry:
                _check_existing_request(
                    message=message,
                    conversation=conversation,
                    body=body,
                    actor=actor,
                    **request_payload,
                )
            else:
                if conversation.assigned_to_id != actor.id:
                    raise PermissionDenied(
                        "A conversa tem de estar atribuída a si antes de enviar uma mensagem."
                    )
                check_reply(
                    conversation=conversation,
                    now=timezone.now(),
                    template=template_payload is not None,
                )
                if template_payload is not None:
                    validate_template(
                        account=conversation.channel_identity.channel_account,
                        template_name=template_name,
                        language=template_payload["language"],
                        parameters=template_payload["parameters"],
                    )
                try:
                    with transaction.atomic():
                        message = Message.objects.create(
                            conversation=conversation,
                            channel_account=conversation.channel_identity.channel_account,
                            direction=Message.Direction.OUTBOUND,
                            body=body,
                            kind=Message.Kind.TEMPLATE
                            if template_payload is not None
                            else Message.Kind.TEXT,
                            template_name=template_name,
                            template_payload=template_payload,
                            state=Message.State.PENDING,
                            client_request_key=client_request_key,
                            sent_by=actor,
                        )
                except IntegrityError:  # the same key was admitted in another transaction
                    message = Message.objects.get(client_request_key=client_request_key)
                    retry = True
                    _check_existing_request(
                        message=message,
                        conversation=conversation,
                        body=body,
                        actor=actor,
                        **request_payload,
                    )
    if message.state != Message.State.PENDING or message.error_code not in (
        None,
        "provider_unreachable",
    ):
        return message
    conversation = Conversation.objects.select_related("channel_identity__channel_account").get(
        id=message.conversation_id
    )
    if not conversation.channel_identity.channel_account.is_active:
        Message.objects.filter(id=message.id, state=Message.State.PENDING).update(
            state=Message.State.FAILED, error_code="channel_account_inactive"
        )
        message.refresh_from_db()
        return message
    if retry:  # may come after an opt-out; the window was checked for the first attempt
        check_reply(
            conversation=conversation,
            now=timezone.now(),
            template=message.kind == Message.Kind.TEMPLATE
            or message.error_code != "provider_unreachable",
        )
        if message.kind == Message.Kind.TEMPLATE:
            validate_template(
                account=conversation.channel_identity.channel_account,
                template_name=message.template_name,
                **message.template_payload,
            )
    if not _claim_delivery(message=message):
        return message
    return _deliver(message=message, conversation=conversation)


def _check_existing_request(
    *,
    message: Message,
    conversation: Conversation,
    body: str,
    actor: User,
    template_name: str | None = None,
    template_payload: dict | None = None,
) -> None:
    """Validate an idempotent request without making a later reassignment replay it.

    The actor who created the outbound record may retrieve its outcome after a release or a new
    assignment.  No other staff member can use the key as a shortcut around ownership.
    """
    kind = Message.Kind.TEMPLATE if template_payload is not None else Message.Kind.TEXT
    if (
        message.conversation_id != conversation.id
        or message.body != body
        or message.kind != kind
        or message.template_name != template_name
        or message.template_payload != template_payload
    ):
        raise ConflictError()
    if message.sent_by_id != actor.id:
        raise PermissionDenied("Só quem iniciou este envio pode consultar ou repetir o pedido.")


def _claim_delivery(*, message: Message) -> bool:
    """Claim one pending request before its provider call without holding a transaction open.

    The durable marker prevents a same-key request in another web process from dispatching the
    same message while the first provider call is in flight. Recovery of an interrupted claim is
    deliberately a later reconciliation concern; it must not cause a blind resend here.
    """
    if message.error_code not in (None, "provider_unreachable"):
        message.refresh_from_db()
        return False
    now = timezone.now()
    with transaction.atomic():
        if message.error_code == "provider_unreachable":
            # This retry makes a new provider attempt. Serialize renewed authorization with
            # claim/release, rather than treating it as a read of an already-known outcome.
            current = Conversation.objects.select_for_update().get(id=message.conversation_id)
            if current.assigned_to_id != message.sent_by_id:
                raise PermissionDenied(
                    "A conversa tem de estar atribuída a si antes de repetir o envio."
                )
        claimed = Message.objects.filter(
            id=message.id,
            state=Message.State.PENDING,
            error_code=message.error_code,
        ).update(error_code=DISPATCH_IN_PROGRESS, updated_at=now, sent_at=now)
        if claimed:
            # Keep the claim and its recovery task atomic: a stopped process cannot leave an
            # in-flight message without a later, non-sending reconciliation.
            from .tasks import reconcile_interrupted_dispatches as recovery_task

            recovery_task.using(run_after=now + INTERRUPTED_DISPATCH_GRACE).enqueue()
    message.refresh_from_db()
    return bool(claimed)


def reconcile_interrupted_dispatches(*, now: datetime) -> int:
    """Make an old in-flight provider call explicit without ever sending it again.

    A running request has a short grace period.  Once that period passes, no process can safely
    claim whether the provider accepted the request, so the durable result becomes UNKNOWN.
    """
    cutoff = now - INTERRUPTED_DISPATCH_GRACE
    return Message.objects.filter(
        state=Message.State.PENDING,
        error_code=DISPATCH_IN_PROGRESS,
        updated_at__lte=cutoff,
    ).update(state=Message.State.UNKNOWN, error_code=DISPATCH_OUTCOME_UNKNOWN, updated_at=now)


def _deliver(*, message: Message, conversation: Conversation) -> Message:
    identity = conversation.channel_identity
    try:
        provider = providers.messaging(identity.channel_account.provider)
        destination = {
            "account_id": identity.channel_account.external_account_id,
            "recipient_id": identity.external_identity_id,
            "request_key": message.client_request_key,
        }
        if message.kind == Message.Kind.TEMPLATE:
            sent = provider.send_template(
                **destination, template_name=message.template_name, **message.template_payload
            )
        else:
            sent = provider.send_text(
                **destination,
                body=message.body,
                last_inbound_at=conversation.last_inbound_at,
                provider=identity.channel_account.provider,
            )
    except ProviderUnavailable as error:
        dispatched = getattr(error, "dispatched", True)
        Message.objects.filter(id=message.id, state=Message.State.PENDING).update(
            state=Message.State.UNKNOWN if dispatched else Message.State.PENDING,
            error_code=error.code if dispatched else "provider_unreachable",
        )
        message.refresh_from_db()
        return message
    except ProviderError as error:
        Message.objects.filter(id=message.id).filter(
            Q(state=Message.State.PENDING, error_code=DISPATCH_IN_PROGRESS)
            | Q(state=Message.State.UNKNOWN, error_code=DISPATCH_OUTCOME_UNKNOWN)
        ).update(state=Message.State.FAILED, error_code=error.code)
        message.refresh_from_db()
        return message
    with transaction.atomic():
        ChannelAccount.objects.select_for_update().get(id=message.channel_account_id)
        finalized = (
            Message.objects.filter(id=message.id)
            .filter(
                Q(state=Message.State.PENDING, error_code=DISPATCH_IN_PROGRESS)
                | Q(state=Message.State.UNKNOWN, error_code=DISPATCH_OUTCOME_UNKNOWN)
            )
            .update(
                state=Message.State.SENT,
                provider_message_id=sent.provider_message_id,
                provider_confirmed_at=timezone.now(),
                error_code=None,
            )
        )
        message.refresh_from_db()
        if not finalized:
            return message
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
    if find_by_phone(phone=_whatsapp_number(identity)).exists():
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
def create_contact_for_identity(
    *,
    identity: ChannelIdentity,
    display_name: str,
    expected_version: int,
    actor: User,
    ip_address: str | None = None,
) -> ChannelIdentity:
    """Staff create the person behind a conversation and link it, in one step: when the
    conversation changed meanwhile, no contact is left behind. The channel is the source, and a
    WhatsApp identity is also the person's number. Someone who has it already is only flagged
    (RF-04). A conversation that has a contact keeps it; `link_identity` corrects a wrong one."""
    provider = identity.channel_account.provider
    phone = normalize_phone(_whatsapp_number(identity)) if provider == Provider.WHATSAPP else None
    contact = create_contact(
        display_name=display_name, source=LeadSource(provider), phone=phone, actor=actor
    )
    return _set_link(
        identity=identity,
        expected_version=expected_version,
        contact=contact,
        state=ChannelIdentity.LinkState.LINKED,
        action=AuditEvent.Action.LINK,
        actor=actor,
        ip_address=ip_address,
        relink=False,
    )


def _whatsapp_number(identity: ChannelIdentity) -> str:
    return f"+{identity.external_identity_id.lstrip('+')}"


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


def _set_link(
    *, identity, expected_version, contact, state, action, actor, ip_address, relink=True
):
    # Lock the row and compare its version, so the audited "before" is the state replaced.
    identity = ChannelIdentity.objects.select_for_update().get(id=identity.id)
    if identity.version != expected_version:
        raise ConflictError()
    if contact is None and identity.link_state != ChannelIdentity.LinkState.LINKED:
        raise DomainError({"code": "not_linked", "message": "Esta identidade não está ligada."})
    if not relink and identity.link_state == ChannelIdentity.LinkState.LINKED:
        raise DomainError(
            {"code": "already_linked", "message": "Esta conversa já tem um contacto associado."}
        )
    if (
        contact
        and Message.objects.filter(
            conversation__channel_identity=identity, appointment__isnull=False
        )
        .exclude(appointment__contact=contact)
        .exists()
    ):
        raise DomainError(
            {
                "code": "classified_message_contact_mismatch",
                "message": "A associação criaria uma classificação de marcação inconsistente.",
            }
        )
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


@transaction.atomic
def mark_read(
    *, conversation: Conversation, observed_unread_revision: int, actor: User
) -> Conversation:
    """Clear unread items only for the inbound-message generation staff actually saw.

    Inbound delivery and this acknowledgement lock the same row. An inbound message that locks
    first advances the revision and causes this stale acknowledgement to conflict; an inbound
    message that locks afterwards increments the count after this clear. Neither ordering loses it.
    """
    current = Conversation.objects.select_for_update().get(id=conversation.id)
    if current.unread_revision != observed_unread_revision:
        raise ConflictError()
    current.unread_count = 0
    current.save(update_fields=["unread_count", "updated_at"])
    return current


@transaction.atomic
def claim_conversation(
    *,
    conversation: Conversation,
    expected_assignment_version: int,
    actor: User,
    ip_address: str | None = None,
) -> Conversation:
    """Atomically assign an unowned conversation to the requesting staff member.

    A current owner may repeat the claim safely. Any stale view or competing owner receives a
    conflict instead of replacing the current assignment.
    """
    current = Conversation.objects.select_for_update().get(id=conversation.id)
    if current.assignment_version != expected_assignment_version:
        raise ConflictError()
    if current.assigned_to_id == actor.id:
        return current
    if current.assigned_to_id is not None:
        raise ConflictError()
    current.assigned_to = actor
    current.assignment_version += 1
    current.save(update_fields=["assigned_to", "assignment_version", "updated_at"])
    record_audit(
        actor=actor,
        action=AuditEvent.Action.UPDATE,
        entity=current,
        changes={"assigned_to": [None, str(actor.id)]},
        ip_address=ip_address,
    )
    return current


@transaction.atomic
def release_conversation(
    *,
    conversation: Conversation,
    expected_assignment_version: int,
    actor: User,
    ip_address: str | None = None,
) -> Conversation:
    """Release the requester's current conversation assignment with compare-and-swap safety."""
    current = Conversation.objects.select_for_update().get(id=conversation.id)
    if current.assignment_version != expected_assignment_version:
        raise ConflictError()
    if current.assigned_to_id is None:
        raise DomainError({"code": "not_assigned", "message": "A conversa não tem responsável."})
    if current.assigned_to_id != actor.id:
        raise PermissionDenied()
    before = str(current.assigned_to_id)
    current.assigned_to = None
    current.assignment_version += 1
    current.save(update_fields=["assigned_to", "assignment_version", "updated_at"])
    record_audit(
        actor=actor,
        action=AuditEvent.Action.UPDATE,
        entity=current,
        changes={"assigned_to": [before, None]},
        ip_address=ip_address,
    )
    return current


@transaction.atomic
def classify_reply(
    *, message: Message, appointment_id: UUID, reply: Message.AppointmentReply, actor: User
) -> Message:
    """Link a received reply to its contact's appointment without changing the agenda (RF-14)."""
    if (
        Message.objects.values_list("direction", flat=True).get(id=message.id)
        != Message.Direction.INBOUND
    ):
        raise DomainError(
            {
                "code": "inbound_message_required",
                "message": "Só mensagens recebidas podem ser classificadas.",
            }
        )
    contact = _lock_message_contact(message_id=message.id)
    current = Message.objects.select_for_update().get(id=message.id)
    # Link and classify take the same identity lock, so a relink cannot make the contact check
    # stale between validation and the message update.
    identity = ChannelIdentity.objects.select_for_update().get(
        id=current.conversation.channel_identity_id
    )
    if identity.link_state != ChannelIdentity.LinkState.LINKED or not identity.contact_id:
        raise DomainError(
            {
                "code": "linked_contact_required",
                "message": "Associe primeiro a conversa a um contacto.",
            }
        )
    if identity.contact_id != contact.id:
        raise ConflictError()
    appointment = get_appointment(appointment_id=appointment_id, user=actor)
    if appointment.contact_id != identity.contact_id:
        raise DomainError(
            {
                "code": "appointment_contact_mismatch",
                "message": "A marcação não pertence ao contacto desta conversa.",
            }
        )
    before = (current.appointment_id, current.appointment_reply)
    if before == (appointment.id, reply):
        return current
    current.appointment = appointment
    current.appointment_reply = reply
    current.save(update_fields=["appointment", "appointment_reply", "updated_at"])
    record_audit(
        actor=actor,
        action=AuditEvent.Action.UPDATE,
        entity=current,
        changes={
            "appointment": [str(before[0]) if before[0] else None, str(appointment.id)],
            "appointment_reply": [before[1], reply],
        },
    )
    return current


@transaction.atomic
def handle_appointment_reply(
    *,
    message: Message,
    appointment_id: UUID,
    reply: Message.AppointmentReply,
    actor: User,
    follow_up_owner: UUID | None = None,
    follow_up_due_at: datetime | None = None,
) -> Message:
    """Record staff intent and its assigned task together, or roll back both."""
    needs_task = reply in {
        Message.AppointmentReply.CHANGE_REQUEST,
        Message.AppointmentReply.CANCEL_REQUEST,
    }
    if reply not in Message.AppointmentReply.values:
        raise ValidationError({"reply": "Resposta inválida."})
    if needs_task:
        if follow_up_owner is None or follow_up_due_at is None:
            raise ValidationError("Indique o responsável e o prazo da tarefa.")
        if timezone.is_naive(follow_up_due_at):
            raise ValidationError({"follow_up_due_at": "Indique o fuso horário."})
    elif follow_up_owner is not None or follow_up_due_at is not None:
        raise ValidationError("Uma confirmação não cria uma tarefa.")
    classified = classify_reply(
        message=message,
        appointment_id=appointment_id,
        reply=reply,
        actor=actor,
    )
    if needs_task:
        owner = User.objects.filter(pk=follow_up_owner, is_active=True).first()
        if owner is None:
            raise DomainError({"code": "owner_unavailable", "message": "Responsável indisponível."})
        create_message_follow_up(
            message=classified, owner=owner, due_at=follow_up_due_at, actor=actor
        )
    return Message.objects.select_related("follow_up_source__task").get(pk=classified.pk)


def _lock_message_contact(*, message_id: UUID) -> Contact:
    """Contact precedes Message/Identity and booking locks in task-related writes.

    NO KEY UPDATE serializes contact availability without blocking a link's FK
    key-share check while that link holds Identity. Recheck identity after locking.
    """
    contact_id = Message.objects.values_list(
        "conversation__channel_identity__contact_id", flat=True
    ).get(id=message_id)
    if contact_id is None:
        raise DomainError({"code": "linked_contact_required", "message": "Associe o contacto."})
    return Contact.objects.select_for_update(no_key=True).get(id=contact_id)


@transaction.atomic
def create_message_follow_up(
    *, message: Message, owner: User, due_at: datetime, actor: User
) -> FollowUp:
    """One task per message source; preserve original intent and reject conflicting retries."""
    if not User.objects.filter(pk=getattr(actor, "pk", None), is_active=True).exists():
        raise PermissionDenied()
    contact = _lock_message_contact(message_id=message.pk)
    current = Message.objects.select_for_update().get(pk=message.pk)
    identity = ChannelIdentity.objects.select_for_update().get(
        pk=current.conversation.channel_identity_id
    )
    if identity.link_state != ChannelIdentity.LinkState.LINKED or not identity.contact_id:
        raise DomainError({"code": "linked_contact_required", "message": "Associe o contacto."})
    if identity.contact_id != contact.id:
        raise ConflictError()
    if not current.appointment_id:
        raise DomainError({"code": "appointment_required", "message": "Associe a marcação."})
    appointment = get_appointment(appointment_id=current.appointment_id, user=actor)
    if appointment.contact_id != identity.contact_id:
        raise DomainError(
            {"code": "appointment_contact_mismatch", "message": "Contacto diferente."}
        )
    if contact.archived_at or contact.anonymized_at or contact.merged_into_id:
        raise DomainError({"code": "contact_unavailable", "message": "Contacto indisponível."})
    existing = MessageFollowUp.objects.select_related("task").filter(message=current).first()
    if current.direction == Message.Direction.INBOUND and current.appointment_reply in {
        Message.AppointmentReply.CHANGE_REQUEST,
        Message.AppointmentReply.CANCEL_REQUEST,
    }:
        reason = current.appointment_reply
        title = "Verificar pedido sobre marcação"
    elif current.direction == Message.Direction.OUTBOUND and current.state == Message.State.FAILED:
        reason = MessageFollowUp.Reason.DELIVERY_FAILURE
        title = "Verificar falha de envio"
    else:
        if existing:
            raise ConflictError()
        raise DomainError({"code": "follow_up_source_invalid", "message": "Origem inválida."})
    if not User.objects.filter(pk=getattr(owner, "pk", None), is_active=True).exists():
        raise DomainError({"code": "owner_unavailable", "message": "Responsável indisponível."})
    notification_source = (
        NotificationFollowUp.objects.select_for_update(of=("self",))
        .select_related("task", "job")
        .filter(
            job__message_id=current.id,
            job__appointment_id=appointment.id,
            job_id=current.client_request_key,
        )
        .first()
    )
    if notification_source and _bound_notification_message(notification_source.job) is None:
        notification_source = None
    if existing:
        if (
            existing.appointment_id != appointment.id
            or existing.reason != reason
            or existing.task.owner_id != owner.pk
            or existing.task.due_at != due_at
            or existing.task.contact_id != identity.contact_id
        ):
            raise ConflictError()
        if notification_source:
            if notification_source.task_id not in {None, existing.task_id}:
                raise ConflictError()
            _bind_notification_task(notification_source, existing.task, actor=actor)
        return existing.task
    if notification_source and notification_source.task_id:
        task = notification_source.task
        if (
            task.owner_id != owner.pk
            or task.due_at != due_at
            or task.contact_id != identity.contact_id
        ):
            raise ConflictError()
    else:
        task = create_follow_up(
            contact_id=identity.contact_id,
            title=title,
            due_at=due_at,
            owner=owner,
            waiting_on=FollowUp.WaitingOn.CLINIC,
            actor=actor,
        )
    source = MessageFollowUp.objects.create(
        message=current,
        task=task,
        appointment=appointment,
        reason=reason,
    )
    record_audit(actor=actor, action=AuditEvent.Action.CREATE, entity=source)
    if notification_source:
        _bind_notification_task(notification_source, task, actor=actor)
    return task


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


@transaction.atomic
def prepare_notification_message(
    *, job_id: UUID, identity_id: UUID, template_name: str, language: str
) -> Message:
    """Prepare one system-owned notification; never dispatch or change staff ownership.

    The dispatcher must recheck current eligibility and claim the attempt separately.
    Lock Contact before Appointment/Job to match task writes and booking invalidation,
    and Conversation before Identity to match staff-send admission. The job UUID is the send key.
    """
    appointment, job = _lock_notification(job_id=job_id)
    if (
        job.state != NotificationJob.State.SCHEDULED
        or job.kind not in {NotificationJob.Kind.CONFIRMATION, NotificationJob.Kind.REMINDER_24H}
        or job.due_at > timezone.now()
        or job.appointment_version != appointment.version
        or appointment.state != AppointmentState.CONFIRMED
        or appointment.sync_state != SyncState.SYNCED
        or appointment.pending_change is not None
        or appointment.starts_at <= timezone.now()
        or appointment.calendar_id is None
        or not appointment.calendar.is_active
        or appointment.contact.anonymized_at is not None
        or appointment.contact.merged_into_id is not None
    ):
        raise DomainError(
            {
                "code": "notification_not_eligible",
                "message": "Esta confirmação não está pronta para envio.",
            }
        )
    if job.channel_identity_id is not None and job.channel_identity_id != identity_id:
        raise ConflictError()
    if not ChannelIdentity.objects.filter(id=identity_id).exists():
        raise DomainError(
            {"code": "notification_destination_unavailable", "message": "Destino indisponível."}
        )
    conversation, _ = Conversation.objects.get_or_create(channel_identity_id=identity_id)
    conversation = Conversation.objects.select_for_update().get(id=conversation.id)
    identity = (
        ChannelIdentity.objects.select_for_update(of=("self",))
        .select_related("channel_account")
        .get(id=identity_id)
    )
    if (
        identity.link_state != ChannelIdentity.LinkState.LINKED
        or identity.contact_id != appointment.contact_id
        or identity.channel_account.provider != Provider.WHATSAPP
        or not identity.channel_account.is_active
        or conversation.state != Conversation.State.OPEN
    ):
        raise DomainError(
            {"code": "notification_destination_unavailable", "message": "Destino indisponível."}
        )
    check_reply(conversation=conversation, now=timezone.now(), template=True)
    if job.kind == NotificationJob.Kind.REMINDER_24H and not check_reminder_consent(
        contact_id=appointment.contact_id
    ):
        raise DomainError({"code": "opted_out", "message": "Este contacto recusou lembretes."})
    local_start = appointment.starts_at.astimezone(ZoneInfo("Europe/Lisbon"))
    parameters = [local_start.strftime("%d/%m/%Y"), local_start.strftime("%H:%M")]
    validate_template(
        account=identity.channel_account,
        template_name=template_name,
        language=language,
        parameters=parameters,
    )
    payload = {"language": language, "parameters": parameters}
    label = "Lembrete" if job.kind == NotificationJob.Kind.REMINDER_24H else "Confirmação"
    body = f"{label} da marcação: {parameters[0]} às {parameters[1]}."
    if job.message_id is not None:
        message = job.message
        if (
            message.conversation_id != conversation.id
            or message.channel_account_id != identity.channel_account_id
            or message.appointment_id != appointment.id
            or message.client_request_key != job.id
            or message.sent_by_id is not None
            or message.direction != Message.Direction.OUTBOUND
            or message.kind != Message.Kind.TEMPLATE
            or message.template_name != template_name
            or message.template_payload != payload
            or message.body != body
        ):
            raise ConflictError()
        return message
    try:
        message = Message.objects.create(
            conversation=conversation,
            channel_account=identity.channel_account,
            appointment=appointment,
            direction=Message.Direction.OUTBOUND,
            kind=Message.Kind.TEMPLATE,
            body=body,
            state=Message.State.PENDING,
            sent_by=None,
            client_request_key=job.id,
            template_name=template_name,
            template_payload=payload,
        )
    except IntegrityError as error:
        raise ConflictError() from error
    job.channel_identity = identity
    job.message = message
    job.save(update_fields=["channel_identity", "message", "updated_at"])
    return message


def _queue_notification_reconciliation(*, message_id: UUID) -> None:
    """Queue bookkeeping without taking booking locks under event account locks."""
    from .tasks import reconcile_notification_outcome as task

    for job_id in NotificationJob.objects.filter(message_id=message_id).values_list(
        "id", flat=True
    ):
        task.enqueue(str(job_id))


def _set_notification_outcome(job, state, code=None):
    job.state, job.error_code = state, code
    job.save(update_fields=["state", "error_code", "updated_at"])
    if state == NotificationJob.State.FAILED and job.appointment.calendar_id:
        source, created = _notification_failure_source(job)
        if created:
            from .tasks import create_notification_follow_up as task

            task.enqueue(str(source.job_id))
    return job


def _bound_notification_message(job):
    message = Message.objects.select_related("conversation__channel_identity").get(
        id=job.message_id
    )
    if (
        message.client_request_key != job.id
        or message.sent_by_id is not None
        or message.appointment_id != job.appointment_id
        or message.kind != Message.Kind.TEMPLATE
        or message.direction != Message.Direction.OUTBOUND
        or message.conversation.channel_identity_id != job.channel_identity_id
        or message.channel_account_id != message.conversation.channel_identity.channel_account_id
    ):
        return None
    return message


def _lock_notification(*, job_id):
    """Caller opens a transaction; Contact -> Appointment -> Job matches task creation."""
    appointment_id, contact_id = NotificationJob.objects.values_list(
        "appointment_id", "appointment__contact_id"
    ).get(id=job_id)
    Contact.objects.select_for_update(no_key=True).get(id=contact_id)
    appointment = (
        Appointment.objects.select_for_update(of=("self",), no_key=True)
        .select_related("calendar", "contact")
        .defer(*private_contact_fields(path="contact"))
        .get(id=appointment_id)
    )
    job = NotificationJob.objects.select_for_update().get(id=job_id)
    if job.appointment_id != appointment.id or appointment.contact_id != contact_id:
        raise ConflictError()
    return appointment, job


def _notification_obsolete(job, appointment, *, now):
    return (
        job.appointment_version != appointment.version
        or appointment.state != AppointmentState.CONFIRMED
        or appointment.starts_at <= now
        or appointment.calendar_id is None
        or not appointment.calendar.is_active
    )


def _refresh_notification_outcome(job, appointment, *, now):
    """Caller holds the job lock; this never admits or sends a provider request."""
    if (
        job.state in {NotificationJob.State.CANCELLED, NotificationJob.State.SUPERSEDED}
        or not job.message_id
    ):
        return job
    message = _bound_notification_message(job)
    if message is None:
        return _set_notification_outcome(
            job, NotificationJob.State.FAILED, "notification_attempt_conflict"
        )
    if message.state in {Message.State.SENT, Message.State.DELIVERED, Message.State.READ}:
        return _set_notification_outcome(job, NotificationJob.State.SENT)
    if message.state == Message.State.FAILED:
        return _set_notification_outcome(
            job, NotificationJob.State.FAILED, message.error_code or "provider_rejected"
        )
    if message.state == Message.State.UNKNOWN:
        return _set_notification_outcome(
            job, NotificationJob.State.UNKNOWN, message.error_code or DISPATCH_OUTCOME_UNKNOWN
        )
    if message.error_code == "provider_unreachable" and job.state == NotificationJob.State.SENDING:
        # A failed pre-dispatch call is known not to have sent. Never revive its old
        # booking version or take the scheduled slot belonging to newer work.
        if (
            _notification_obsolete(job, appointment, now=now)
            or NotificationJob.objects.filter(
                appointment_id=job.appointment_id,
                kind=job.kind,
                state=NotificationJob.State.SCHEDULED,
            )
            .exclude(id=job.id)
            .exists()
        ):
            return _refuse_notification(
                job, NotificationJob.State.SUPERSEDED, "notification_obsolete"
            )
        if job.attempts >= 3:
            Message.objects.filter(
                id=message.id, state=Message.State.PENDING, error_code="provider_unreachable"
            ).update(state=Message.State.FAILED)
            message.refresh_from_db()
            if message.state != Message.State.FAILED:
                return _refresh_notification_outcome(job, appointment, now=now)
            return _set_notification_outcome(
                job, NotificationJob.State.FAILED, "provider_unreachable"
            )
        from .tasks import dispatch_booking_notification as retry_task

        job.state, job.error_code = NotificationJob.State.SCHEDULED, "provider_unreachable"
        job.due_at = now + timedelta(minutes=1)
        try:
            with transaction.atomic():
                job.save(update_fields=["state", "error_code", "due_at", "updated_at"])
        except IntegrityError:
            # Preserve the newer slot even if an external writer did not take the
            # documented appointment lock. A retry is never worth reviving stale work.
            return _refuse_notification(
                job, NotificationJob.State.SUPERSEDED, "notification_obsolete"
            )
        retry_task.using(run_after=job.due_at).enqueue(str(job.id))
    return job


def reconcile_notification_outcome(*, job_id: UUID, now: datetime) -> NotificationJob:
    """Recover expired claims, then reflect their durable outcome; never resend an unknown call."""
    reconcile_interrupted_dispatches(now=now)
    with transaction.atomic():
        appointment, job = _lock_notification(job_id=job_id)
        return _refresh_notification_outcome(job, appointment, now=now)


def _refuse_notification(job, state, code):
    if job.message_id:
        # A refusal before admission can close only a known unattempted/pre-dispatch record.
        Message.objects.filter(
            id=job.message_id,
            state=Message.State.PENDING,
            client_request_key=job.id,
            sent_by__isnull=True,
            appointment_id=job.appointment_id,
            direction=Message.Direction.OUTBOUND,
            kind=Message.Kind.TEMPLATE,
        ).filter(Q(error_code__isnull=True) | Q(error_code="provider_unreachable")).update(
            state=Message.State.FAILED, error_code=code
        )
    return _set_notification_outcome(job, state, code)


def _notification_identity(job, appointment):
    if job.channel_identity_id:
        return ChannelIdentity.objects.get(id=job.channel_identity_id)
    candidates = list(
        ChannelIdentity.objects.filter(
            contact_id=appointment.contact_id,
            link_state=ChannelIdentity.LinkState.LINKED,
            channel_account__provider=Provider.WHATSAPP,
            channel_account__is_active=True,
        ).order_by("id")[:2]
    )
    if len(candidates) != 1:
        code = (
            "notification_identity_missing" if not candidates else "notification_identity_ambiguous"
        )
        raise DomainError(
            {"code": code, "message": "Escolha um destino de WhatsApp para esta marcação."}
        )
    return candidates[0]


def _notification_template(job, identity):
    catalog, enable_field = _configured_template_catalog()
    account_catalog = (
        catalog.get(identity.channel_account.external_account_id, {})
        if isinstance(catalog, dict)
        else {}
    )
    selected = (
        [
            (name, definition.get("language"))
            for name, definition in account_catalog.items()
            if isinstance(definition, dict)
            and definition.get("notification_kind") == job.kind
            and definition.get(enable_field) is True
        ]
        if isinstance(account_catalog, dict)
        else []
    )
    if len(selected) != 1:
        raise DomainError(
            {
                "code": "template_not_available",
                "message": "Configure um modelo de confirmação aprovado.",
            }
        )
    if job.message_id:
        bound = job.message
        if (bound.template_name, (bound.template_payload or {}).get("language")) != selected[0]:
            raise ConflictError()
    return selected[0]


def dispatch_notification(*, job: NotificationJob) -> NotificationJob:
    """Admit a current system notification, commit its claim, then call the provider."""
    now = timezone.now()
    with transaction.atomic():
        appointment, current = _lock_notification(job_id=job.id)
        now = timezone.now()
        if current.state != NotificationJob.State.SCHEDULED:
            return _refresh_notification_outcome(current, appointment, now=now)
        if (
            current.kind
            not in {
                NotificationJob.Kind.CONFIRMATION,
                NotificationJob.Kind.REMINDER_24H,
            }
            or current.due_at > now
        ):
            return current
        if _notification_obsolete(current, appointment, now=now):
            return _refuse_notification(
                current, NotificationJob.State.SUPERSEDED, "notification_obsolete"
            )
        if appointment.sync_state != SyncState.SYNCED or appointment.pending_change is not None:
            return current
        if current.message_id and current.message.state != Message.State.PENDING:
            return _refresh_notification_outcome(current, appointment, now=now)
        try:
            identity = _notification_identity(current, appointment)
            name, language = _notification_template(current, identity)
            message = prepare_notification_message(
                job_id=current.id, identity_id=identity.id, template_name=name, language=language
            )
        except DomainError as error:
            code = str(error.detail.get("code", "notification_not_eligible"))
            state = (
                NotificationJob.State.CANCELLED
                if code == "opted_out"
                else NotificationJob.State.FAILED
            )
            return _refuse_notification(current, state, code)
        except ConflictError:
            return _refuse_notification(
                current, NotificationJob.State.FAILED, "notification_attempt_conflict"
            )
        # A known pre-dispatch failure is renewed only through this locked, revalidated job.
        # Public staff retries retain their independent owner checks.
        if message.error_code == "provider_unreachable":
            Message.objects.filter(
                id=message.id, state=Message.State.PENDING, error_code="provider_unreachable"
            ).update(error_code=None)
            message.refresh_from_db()
        if not _claim_delivery(message=message):
            current.refresh_from_db()
            return _refresh_notification_outcome(current, appointment, now=now)
        current.refresh_from_db()
        current.state, current.error_code = NotificationJob.State.SENDING, None
        current.attempts += 1
        current.dispatched_at = now
        current.save(
            update_fields=["state", "error_code", "attempts", "dispatched_at", "updated_at"]
        )
        from .tasks import reconcile_notification_outcome as recovery_task

        recovery_task.using(run_after=now + INTERRUPTED_DISPATCH_GRACE).enqueue(str(current.id))
        conversation = Conversation.objects.select_related("channel_identity__channel_account").get(
            id=message.conversation_id
        )
    _deliver(message=message, conversation=conversation)
    with transaction.atomic():
        appointment, current = _lock_notification(job_id=current.id)
        return _refresh_notification_outcome(current, appointment, now=timezone.now())


def dispatch_stored_notification(*, job_id: UUID) -> NotificationJob:
    """The existing database worker's entry point; no HTTP authority is introduced."""
    return dispatch_notification(job=NotificationJob.objects.get(id=job_id))


def _notification_failure_source(job):
    source, created = NotificationFollowUp.objects.get_or_create(
        job=job,
        defaults={"due_at": min(timezone.now() + timedelta(hours=1), job.appointment.starts_at)},
    )
    if created:
        record_audit(actor=None, action=AuditEvent.Action.CREATE, entity=source)
    return source, created


def _bind_notification_task(source, task, *, actor=None):
    if source.task_id == task.id:
        return
    source.task, source.error_code = task, None
    source.save(update_fields=["task", "error_code", "updated_at"])
    record_audit(
        actor=actor,
        action=AuditEvent.Action.UPDATE,
        entity=source,
        changes={"task": [None, str(task.id)]},
    )


def _notification_follow_up_owner(job, appointment):
    """Snapshot current eligible routing; ambiguity never picks a random conversation."""
    identity_id = job.channel_identity_id
    if job.message_id:
        bound = _bound_notification_message(job)
        if bound:
            identity_id = bound.conversation.channel_identity_id
    conversations = Conversation.objects.filter(
        channel_identity__contact_id=appointment.contact_id,
        channel_identity__link_state=ChannelIdentity.LinkState.LINKED,
        channel_identity__channel_account__provider=Provider.WHATSAPP,
    )
    if identity_id:
        conversations = conversations.filter(channel_identity_id=identity_id)
    candidates = list(conversations.values_list("assigned_to_id", flat=True).order_by("id")[:2])
    conversation_owner = candidates[0] if len(candidates) == 1 else None
    for candidate in [conversation_owner, job.requested_by_id, appointment.created_by_id]:
        if candidate:
            owner = (
                User.objects.select_for_update(no_key=True)
                .filter(pk=candidate, is_active=True)
                .first()
            )
            if owner:
                return owner
    return None


@transaction.atomic
def ensure_notification_follow_up(*, job_id: UUID) -> NotificationFollowUp | None:
    """Create/recover staff work, never send. Serialize with manual source creation.

    Contact precedes appointment/job/source; no Message lock or Message FK write
    here. Manual source and classification writes also take Contact first.
    """
    contact_id = NotificationJob.objects.values_list("appointment__contact_id", flat=True).get(
        id=job_id
    )
    contact = Contact.objects.select_for_update(no_key=True).get(id=contact_id)
    appointment, job = _lock_notification(job_id=job_id)
    if appointment.contact_id != contact.id:
        raise ConflictError()
    if not appointment.calendar_id:
        return None
    source = NotificationFollowUp.objects.select_for_update().filter(job=job).first()
    from .reminder_policy import review_is_obsolete

    if review_is_obsolete(job):
        return source
    if source is None:
        if job.state != NotificationJob.State.FAILED:
            return None
        source, _ = _notification_failure_source(job)
    if source.task_id:
        return source
    if appointment.starts_at < source.due_at:
        source.due_at = appointment.starts_at
        source.save(update_fields=["due_at", "updated_at"])
    if contact.archived_at or contact.anonymized_at or contact.merged_into_id:
        source.error_code = "contact_unavailable"
    else:
        bound = _bound_notification_message(job) if job.message_id else None
        existing = (
            MessageFollowUp.objects.select_related("task").filter(message=bound).first()
            if bound
            else None
        )
        if (
            existing
            and existing.task.contact_id == contact.id
            and existing.appointment_id == appointment.id
        ):
            _bind_notification_task(source, existing.task)
            return source
        owner = _notification_follow_up_owner(job, appointment)
        if owner is None:
            source.error_code = "owner_unavailable"
        else:
            try:
                with transaction.atomic():
                    task = create_system_follow_up(
                        contact_id=contact.id,
                        title=(
                            "Rever horário do lembrete"
                            if job.error_code == "reminder_schedule_review"
                            else "Verificar falha de envio"
                        ),
                        due_at=source.due_at,
                        owner=owner,
                        waiting_on=FollowUp.WaitingOn.CLINIC,
                    )
                    _bind_notification_task(source, task)
                    return source
            except DomainError as error:
                source.error_code = (
                    str(error.detail["code"])
                    if error.detail.get("code") in {"owner_unavailable", "contact_unavailable"}
                    else "follow_up_unavailable"
                )
    source.save(update_fields=["error_code", "updated_at"])
    return source


@transaction.atomic
def recheck_notification_follow_up(*, job_id: UUID, actor: User) -> NotificationFollowUp:
    """Staff task recovery only. No destination override, provider call or message retry."""
    from .reminder_policy import review_is_obsolete
    from .selectors import get_notification_for_recheck

    if not User.objects.filter(id=getattr(actor, "id", None), is_active=True).exists():
        raise PermissionDenied()
    get_notification_for_recheck(job_id=job_id, user=actor)
    appointment, job = _lock_notification(job_id=job_id)
    if (
        appointment.calendar_id is None
        or appointment.contact.anonymized_at
        or appointment.contact.merged_into_id
    ):
        raise NotFound()
    if review_is_obsolete(job):
        raise DomainError(
            {"code": "reminder_review_obsolete", "message": "Esta revisão já não está atual."}
        )
    if job.state == "UNKNOWN":
        raise DomainError(
            {
                "code": "notification_outcome_unknown",
                "message": "O resultado do envio ainda não está confirmado.",
            }
        )
    prior = NotificationFollowUp.objects.select_related("task").filter(job=job).first()
    if (job.state != "FAILED" and prior is None) or (
        prior and prior.task_id and prior.task.state != FollowUp.State.OPEN
    ):
        raise DomainError(
            {
                "code": "notification_follow_up_unavailable",
                "message": "Esta notificação não tem acompanhamento pendente.",
            }
        )
    source = ensure_notification_follow_up(job_id=job_id)
    if source is None:
        raise ConflictError()
    record_audit(
        actor=actor,
        action=AuditEvent.Action.UPDATE,
        entity=source,
        changes={"follow_up_recheck": [None, str(actor.id)]},
    )
    return source


@transaction.atomic
def queue_booking_confirmation(
    *, appointment_id: UUID, requested_by: User | None = None, only_if_tracked: bool = False
) -> NotificationJob | None:
    """Bind existing database work to one eligible booking version, never send inline.

    Explicit bookings/exports may create first tracking. Background calendar updates
    only replace already tracked work, so imports do not silently start messaging.
    Re-enqueueing SCHEDULED work is safe: dispatch claims, not task count, dedupe sends.
    """
    appointment = (
        Appointment.objects.select_for_update(of=("self",), no_key=True)
        .select_related("calendar", "contact")
        .defer(*private_contact_fields(path="contact"))
        .get(id=appointment_id)
    )
    now = timezone.now()
    if (
        appointment.state != AppointmentState.CONFIRMED
        or appointment.sync_state != SyncState.SYNCED
        or appointment.pending_change is not None
        or appointment.starts_at <= now
        or appointment.calendar_id is None
        or not appointment.calendar.is_active
        or appointment.contact.anonymized_at is not None
        or appointment.contact.merged_into_id is not None
    ):
        return None
    jobs = NotificationJob.objects.filter(
        appointment_id=appointment.id, kind=NotificationJob.Kind.CONFIRMATION
    )
    if only_if_tracked and not jobs.exists():
        return None
    for old in (
        jobs.select_for_update()
        .filter(state=NotificationJob.State.SCHEDULED)
        .exclude(appointment_version=appointment.version)
        .order_by("id")
    ):
        # Version replacement invalidates job eligibility, not another attempt's history.
        _set_notification_outcome(old, NotificationJob.State.SUPERSEDED, "notification_obsolete")
    current = jobs.select_for_update().filter(appointment_version=appointment.version).first()
    if current is None:
        current = NotificationJob.objects.create(
            appointment=appointment,
            appointment_version=appointment.version,
            kind=NotificationJob.Kind.CONFIRMATION,
            due_at=now,
            requested_by=requested_by,
        )
    if current.state == NotificationJob.State.SCHEDULED:
        from .tasks import dispatch_booking_notification as task

        task.using(run_after=current.due_at).enqueue(str(current.id))
    return current


@transaction.atomic
def queue_booking_reminder(
    *, appointment_id: UUID, booked_at: datetime, requested_by: User | None = None
) -> NotificationJob | None:
    """Plan one current reminder; no caller hook is enabled by this boundary alone."""
    from .reminder_policy import decide_reminder

    if booked_at.utcoffset() is None:
        raise ValueError("Booking timestamp must be timezone-aware")
    appointment = (
        Appointment.objects.select_for_update(of=("self",), no_key=True)
        .select_related("calendar", "contact")
        .defer(*private_contact_fields(path="contact"))
        .get(id=appointment_id)
    )
    now = timezone.now()
    if (
        appointment.state != AppointmentState.CONFIRMED
        or appointment.sync_state != SyncState.SYNCED
        or appointment.pending_change is not None
        or appointment.starts_at <= now
        or appointment.calendar_id is None
        or not appointment.calendar.is_active
        or appointment.contact.anonymized_at is not None
        or appointment.contact.merged_into_id is not None
    ):
        return None
    decision = decide_reminder(starts_at=appointment.starts_at, booked_at=booked_at)
    jobs = NotificationJob.objects.filter(
        appointment_id=appointment.id, kind=NotificationJob.Kind.REMINDER_24H
    )
    for old in (
        jobs.select_for_update()
        .filter(state=NotificationJob.State.SCHEDULED)
        .exclude(appointment_version=appointment.version)
        .order_by("id")
    ):
        _set_notification_outcome(old, NotificationJob.State.SUPERSEDED, "notification_obsolete")
    current = jobs.select_for_update().filter(appointment_version=appointment.version).first()
    if current is None and decision.outcome == "SCHEDULED":
        current = NotificationJob.objects.create(
            appointment=appointment,
            appointment_version=appointment.version,
            kind=NotificationJob.Kind.REMINDER_24H,
            due_at=decision.due_at,
            requested_by=requested_by,
        )
    elif current is None and decision.outcome == "REVIEW":
        # due_at is the detection instant, not an invented ambiguous send time.
        current = NotificationJob.objects.create(
            appointment=appointment,
            appointment_version=appointment.version,
            kind=NotificationJob.Kind.REMINDER_24H,
            due_at=now,
            requested_by=requested_by,
        )
        _set_notification_outcome(current, NotificationJob.State.FAILED, "reminder_schedule_review")
    if current and current.state == NotificationJob.State.SCHEDULED:
        from .tasks import dispatch_booking_notification as task

        task.using(run_after=current.due_at).enqueue(str(current.id))
    return current
