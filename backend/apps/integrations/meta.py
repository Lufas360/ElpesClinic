"""Meta (WhatsApp Cloud API, Instagram, Messenger, lead forms, Ads) behind interfaces.

TEE-57 implements MetaMessaging, TEE-29 MetaLeads, and the Ads client follows RF-29. Campaign
writes (RF-28) wait for the client's reconfirmation, so AdsProvider is read-only.

Rules (R-PROVIDER-WRITES, R-SECURITY):
- Every webhook body is checked with `verify_signature` before anything is stored or parsed.
- Sends are idempotent per `request_key`; an ambiguous failure raises ProviderUnavailable.
- Free text outside the 24-hour customer window raises ProviderRejected: send a template.
"""

import hashlib
import hmac
import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from enum import StrEnum
from functools import partial
from typing import Protocol

from .errors import ProviderNotFound, ProviderRejected

CUSTOMER_WINDOW = timedelta(hours=24)


class InstagramAccountType(StrEnum):
    PROFESSIONAL = "PROFESSIONAL"
    CONSUMER = "CONSUMER"


class InstagramMessagePermission(StrEnum):
    GRANTED = "GRANTED"
    MISSING = "MISSING"
    REVOKED = "REVOKED"


class InstagramLoginRoute(StrEnum):
    INSTAGRAM_LOGIN = "INSTAGRAM_LOGIN"
    FACEBOOK_LOGIN = "FACEBOOK_LOGIN"


class InstagramAdditionalPermission(StrEnum):
    BASIC_PROFILE = "BASIC_PROFILE"
    MANAGE_COMMENTS = "MANAGE_COMMENTS"


class InstagramValidationMode(StrEnum):
    MOCK_ONLY = "MOCK_ONLY"


class InstagramReadinessReason(StrEnum):
    PROFESSIONAL_ACCOUNT_REQUIRED = "PROFESSIONAL_ACCOUNT_REQUIRED"
    MESSAGE_PERMISSION_MISSING = "MESSAGE_PERMISSION_MISSING"
    MESSAGE_PERMISSION_REVOKED = "MESSAGE_PERMISSION_REVOKED"


class InstagramAction(StrEnum):
    TEXT_REPLY = "TEXT_REPLY"
    MEDIA_REPLY = "MEDIA_REPLY"


class InstagramReplyDecision(StrEnum):
    ALLOWED = "ALLOWED"
    ACCESS_UNAVAILABLE = "ACCESS_UNAVAILABLE"
    RECIPIENT_INITIATION_REQUIRED = "RECIPIENT_INITIATION_REQUIRED"
    REPLY_WINDOW_EXPIRED = "REPLY_WINDOW_EXPIRED"
    INVALID_INBOUND_TIMESTAMP = "INVALID_INBOUND_TIMESTAMP"
    UNSUPPORTED_ACTION = "UNSUPPORTED_ACTION"


class InstagramHistoryAvailability(StrEnum):
    PARTIAL = "PARTIAL"
    UNAVAILABLE = "UNAVAILABLE"


class MessengerPageAvailability(StrEnum):
    SELECTED = "SELECTED"
    MISSING = "MISSING"


class MessengerMessagePermission(StrEnum):
    GRANTED = "GRANTED"
    MISSING = "MISSING"
    REVOKED = "REVOKED"


class MessengerLoginRoute(StrEnum):
    FACEBOOK_LOGIN = "FACEBOOK_LOGIN"
    BUSINESS_LOGIN = "BUSINESS_LOGIN"


class MessengerAdditionalPermission(StrEnum):
    MANAGE_COMMENTS = "MANAGE_COMMENTS"
    POST_PUBLISHING = "POST_PUBLISHING"


class MessengerValidationMode(StrEnum):
    MOCK_ONLY = "MOCK_ONLY"


class MessengerReadinessReason(StrEnum):
    PAGE_REQUIRED = "PAGE_REQUIRED"
    MESSAGE_PERMISSION_MISSING = "MESSAGE_PERMISSION_MISSING"
    MESSAGE_PERMISSION_REVOKED = "MESSAGE_PERMISSION_REVOKED"


class MessengerAction(StrEnum):
    TEXT_REPLY = "TEXT_REPLY"
    MEDIA_REPLY = "MEDIA_REPLY"


class MessengerReplyDecision(StrEnum):
    ALLOWED = "ALLOWED"
    ACCESS_UNAVAILABLE = "ACCESS_UNAVAILABLE"
    RECIPIENT_INITIATION_REQUIRED = "RECIPIENT_INITIATION_REQUIRED"
    REPLY_WINDOW_EXPIRED = "REPLY_WINDOW_EXPIRED"
    INVALID_INBOUND_TIMESTAMP = "INVALID_INBOUND_TIMESTAMP"
    UNSUPPORTED_ACTION = "UNSUPPORTED_ACTION"


class MessengerReplyRejected(ProviderRejected):
    """A stable mock-policy refusal for a Messenger Page text reply."""

    def __init__(self, reason: MessengerReadinessReason | MessengerReplyDecision):
        self.code = f"messenger_{reason.lower()}"
        super().__init__(self.code)


@dataclass(frozen=True)
class MessengerRoutePermission:
    login_route: MessengerLoginRoute
    message_permission: MessengerMessagePermission


@dataclass(frozen=True)
class MessengerAccessProfile:
    """Declared mock Page facts; they are not evidence of a real Meta connection."""

    page_availability: MessengerPageAvailability
    message_permission: MessengerMessagePermission
    additional_permissions: frozenset[MessengerAdditionalPermission] = frozenset()
    selected_login_route: MessengerLoginRoute = MessengerLoginRoute.FACEBOOK_LOGIN
    route_permissions: tuple[MessengerRoutePermission, ...] = ()

    def selected_message_permission(self) -> MessengerMessagePermission:
        if not self.route_permissions:
            return self.message_permission
        selected = [
            route_permission.message_permission
            for route_permission in self.route_permissions
            if route_permission.login_route == self.selected_login_route
        ]
        if len(selected) == 1:
            return selected[0]
        if MessengerMessagePermission.REVOKED in selected:
            return MessengerMessagePermission.REVOKED
        return MessengerMessagePermission.MISSING


@dataclass(frozen=True)
class MessengerReadiness:
    text_inbound_available: bool
    text_reply_available: bool
    validation_mode: MessengerValidationMode
    reason: MessengerReadinessReason | None


@dataclass(frozen=True)
class MessengerInbound:
    page_id: str
    participant_id: str
    sent_at: datetime


@dataclass(frozen=True)
class MessengerReplyRequest:
    readiness: MessengerReadiness
    page_id: str
    participant_id: str
    inbounds: list[MessengerInbound]
    action: MessengerAction
    evaluated_at: datetime


@dataclass(frozen=True)
class MessengerReplyEvaluation:
    decision: MessengerReplyDecision
    connection_available: bool
    readiness_reason: MessengerReadinessReason | None


def evaluate_messenger_readiness(profile: MessengerAccessProfile) -> MessengerReadiness:
    """Evaluate a selected mock Page route without contacting Meta."""
    if profile.page_availability != MessengerPageAvailability.SELECTED:
        reason = MessengerReadinessReason.PAGE_REQUIRED
    elif profile.selected_message_permission() == MessengerMessagePermission.MISSING:
        reason = MessengerReadinessReason.MESSAGE_PERMISSION_MISSING
    elif profile.selected_message_permission() == MessengerMessagePermission.REVOKED:
        reason = MessengerReadinessReason.MESSAGE_PERMISSION_REVOKED
    else:
        return MessengerReadiness(True, True, MessengerValidationMode.MOCK_ONLY, None)
    return MessengerReadiness(False, False, MessengerValidationMode.MOCK_ONLY, reason)


def evaluate_messenger_reply(request: MessengerReplyRequest) -> MessengerReplyEvaluation:
    """Apply mock reply policy only to inbound activity from the selected Page participant pair."""
    if not request.readiness.text_reply_available:
        return MessengerReplyEvaluation(
            MessengerReplyDecision.ACCESS_UNAVAILABLE, False, request.readiness.reason
        )
    if request.action != MessengerAction.TEXT_REPLY:
        return MessengerReplyEvaluation(MessengerReplyDecision.UNSUPPORTED_ACTION, True, None)
    matching_inbounds = [
        inbound.sent_at
        for inbound in request.inbounds
        if inbound.page_id == request.page_id and inbound.participant_id == request.participant_id
    ]
    if any(inbound_at > request.evaluated_at for inbound_at in matching_inbounds):
        return MessengerReplyEvaluation(
            MessengerReplyDecision.INVALID_INBOUND_TIMESTAMP, True, None
        )
    if not matching_inbounds:
        return MessengerReplyEvaluation(
            MessengerReplyDecision.RECIPIENT_INITIATION_REQUIRED, True, None
        )
    if max(matching_inbounds) + CUSTOMER_WINDOW < request.evaluated_at:
        return MessengerReplyEvaluation(MessengerReplyDecision.REPLY_WINDOW_EXPIRED, True, None)
    return MessengerReplyEvaluation(MessengerReplyDecision.ALLOWED, True, None)


@dataclass(frozen=True)
class InstagramRoutePermission:
    login_route: InstagramLoginRoute
    message_permission: InstagramMessagePermission


class InstagramReplyRejected(ProviderRejected):
    """A safe, stable mock-policy refusal that callers may persist or display."""

    def __init__(self, reason: InstagramReadinessReason | InstagramReplyDecision):
        self.code = f"instagram_{reason.lower()}"
        super().__init__(self.code)


@dataclass(frozen=True)
class InstagramAccessProfile:
    """Declared mock account facts, never proof of a real Meta connection."""

    account_type: InstagramAccountType
    message_permission: InstagramMessagePermission
    additional_permissions: frozenset[InstagramAdditionalPermission] = frozenset()
    selected_login_route: InstagramLoginRoute = InstagramLoginRoute.INSTAGRAM_LOGIN
    route_permissions: tuple[InstagramRoutePermission, ...] = ()

    def selected_message_permission(self) -> InstagramMessagePermission:
        """Return the selected login route's grant, never a grant from another route."""
        if not self.route_permissions:
            return self.message_permission
        selected = [
            route_permission.message_permission
            for route_permission in self.route_permissions
            if route_permission.login_route == self.selected_login_route
        ]
        if len(selected) == 1:
            return selected[0]
        if InstagramMessagePermission.REVOKED in selected:
            return InstagramMessagePermission.REVOKED
        return InstagramMessagePermission.MISSING


@dataclass(frozen=True)
class InstagramReadiness:
    text_inbound_available: bool
    text_reply_available: bool
    validation_mode: InstagramValidationMode
    reason: InstagramReadinessReason | None


@dataclass(frozen=True)
class InstagramReplyRequest:
    readiness: InstagramReadiness
    qualifying_inbound_at: list[datetime]
    action: InstagramAction
    evaluated_at: datetime


@dataclass(frozen=True)
class InstagramReplyEvaluation:
    decision: InstagramReplyDecision
    connection_available: bool
    readiness_reason: InstagramReadinessReason | None


@dataclass(frozen=True)
class InstagramHistoryReport:
    provider_history_available: bool
    complete: bool
    gap_declared: bool


def evaluate_instagram_readiness(profile: InstagramAccessProfile) -> InstagramReadiness:
    """Evaluate declared mock-only Instagram access without contacting Meta."""
    if profile.account_type != InstagramAccountType.PROFESSIONAL:
        reason = InstagramReadinessReason.PROFESSIONAL_ACCOUNT_REQUIRED
    elif profile.selected_message_permission() == InstagramMessagePermission.MISSING:
        reason = InstagramReadinessReason.MESSAGE_PERMISSION_MISSING
    elif profile.selected_message_permission() == InstagramMessagePermission.REVOKED:
        reason = InstagramReadinessReason.MESSAGE_PERMISSION_REVOKED
    else:
        return InstagramReadiness(True, True, InstagramValidationMode.MOCK_ONLY, None)
    return InstagramReadiness(False, False, InstagramValidationMode.MOCK_ONLY, reason)


def evaluate_instagram_reply(request: InstagramReplyRequest) -> InstagramReplyEvaluation:
    """Apply the deterministic mock text-reply policy for one Instagram participant."""
    readiness = request.readiness
    if not readiness.text_reply_available:
        return InstagramReplyEvaluation(
            InstagramReplyDecision.ACCESS_UNAVAILABLE, False, readiness.reason
        )
    if request.action != InstagramAction.TEXT_REPLY:
        return InstagramReplyEvaluation(InstagramReplyDecision.UNSUPPORTED_ACTION, True, None)
    if any(inbound_at > request.evaluated_at for inbound_at in request.qualifying_inbound_at):
        return InstagramReplyEvaluation(
            InstagramReplyDecision.INVALID_INBOUND_TIMESTAMP, True, None
        )
    if not request.qualifying_inbound_at:
        return InstagramReplyEvaluation(
            InstagramReplyDecision.RECIPIENT_INITIATION_REQUIRED, True, None
        )
    latest_inbound = max(request.qualifying_inbound_at)
    if latest_inbound + CUSTOMER_WINDOW < request.evaluated_at:
        return InstagramReplyEvaluation(InstagramReplyDecision.REPLY_WINDOW_EXPIRED, True, None)
    return InstagramReplyEvaluation(InstagramReplyDecision.ALLOWED, True, None)


def report_instagram_history(availability: InstagramHistoryAvailability) -> InstagramHistoryReport:
    """State provider-history gaps explicitly; local retained history is unaffected."""
    return InstagramHistoryReport(
        provider_history_available=availability == InstagramHistoryAvailability.PARTIAL,
        complete=False,
        gap_declared=True,
    )


def verify_signature(*, body: bytes, header: str | None, app_secret: str) -> bool:
    """Checks Meta's `X-Hub-Signature-256: sha256=<hex>` header in constant time."""
    if not header or not header.startswith("sha256=") or not app_secret:
        return False
    expected = hmac.new(app_secret.encode(), body, hashlib.sha256).hexdigest().encode()
    # Compare bytes: compare_digest raises on non-ASCII str, and a bad header must just fail.
    return hmac.compare_digest(expected, header.removeprefix("sha256=").encode("utf-8", "replace"))


@dataclass(frozen=True)
class InboundMessage:
    account_id: str
    sender_id: str
    provider_message_id: str
    sent_at: datetime
    kind: str  # Message.Kind value
    body: str = ""
    sender_name: str = ""
    media: dict | None = None


@dataclass(frozen=True)
class StatusUpdate:
    account_id: str
    provider_message_id: str
    event_type: str  # MessageEvent.EventType value
    occurred_at: datetime
    error_code: str | None = None
    request_key: uuid.UUID | None = None
    sender_id: str | None = None
    watermark: datetime | None = None


@dataclass(frozen=True)
class SentMessage:
    provider_message_id: str
    sent_at: datetime


@dataclass(frozen=True)
class MetaLead:
    leadgen_id: str
    form_id: str
    campaign_id: str | None
    created_at: datetime
    fields: dict[str, str] = field(default_factory=dict)


MEDIA_TYPES = {"image", "audio", "video", "document", "sticker"}
STATUS_TYPES = {"sent", "delivered", "read", "failed"}


def _at(timestamp: str) -> datetime:
    return datetime.fromtimestamp(int(timestamp), tz=UTC)


def _inbound(account_id: str, names: dict[str, str], item: dict) -> InboundMessage:
    kind, body, media = "UNSUPPORTED", "", None
    match item.get("type"):
        case "text":
            kind, body = "TEXT", item.get("text", {}).get("body", "")
        case "button":
            kind, body = "INTERACTIVE_REPLY", item.get("button", {}).get("text", "")
        case "interactive":
            interactive = item.get("interactive", {})
            reply = interactive.get("button_reply") or interactive.get("list_reply", {})
            kind, body = "INTERACTIVE_REPLY", reply.get("title", "")
        case media_type if media_type in MEDIA_TYPES:
            content = item.get(media_type, {})
            kind, body = "MEDIA", content.get("caption", "")
            media = {
                "type": media_type,
                "id": content.get("id"),
                "mime_type": content.get("mime_type"),
            }
    return InboundMessage(
        account_id=account_id,
        sender_id=item["from"],
        provider_message_id=item["id"],
        sent_at=_at(item["timestamp"]),
        kind=kind,
        body=body,
        sender_name=names.get(item["from"], ""),
        media=media,
    )


def _parse_uuid(value) -> uuid.UUID | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return uuid.UUID(value)
    except ValueError:
        return None


def _status(account_id: str, status: dict) -> StatusUpdate | None:
    if status.get("status") not in STATUS_TYPES:
        return None
    code = (status.get("errors") or [{}])[0].get("code")
    return StatusUpdate(
        account_id=account_id,
        provider_message_id=status["id"],
        event_type=status["status"].upper(),
        occurred_at=_at(status["timestamp"]),
        error_code=str(code) if code is not None else None,
        request_key=_parse_uuid(status.get("biz_opaque_callback_data")),
    )


def _each(items, build) -> list:
    """Builds one event per item, skipping items too malformed to identify, so one bad item
    never blocks its valid siblings or makes a delivery unreplayable."""
    events = []
    for item in items if isinstance(items, list) else []:
        try:
            if (event := build(item)) is not None:
                events.append(event)
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError, OSError):
            continue
    return events


def _nonempty_identifier(value: object) -> bool:
    """Provider identifiers are opaque strings, but a blank string is never an identity."""
    return isinstance(value, str) and bool(value.strip())


def parse_whatsapp(payload: dict) -> list[InboundMessage | StatusUpdate]:
    """Normalizes a WhatsApp Cloud API webhook (object `whatsapp_business_account`). Unknown
    message types become UNSUPPORTED placeholders; only the `messages` field is read, so
    echoes of our own sends never come back as inbound messages."""
    if not isinstance(payload, dict) or payload.get("object") != "whatsapp_business_account":
        return []
    events: list[InboundMessage | StatusUpdate] = []
    for change in _each(payload.get("entry"), lambda entry: entry.get("changes", [])):
        for item in change if isinstance(change, list) else []:
            value = item.get("value") if isinstance(item, dict) else None
            if not isinstance(value, dict) or item.get("field") != "messages":
                continue
            metadata = value.get("metadata")
            account_id = metadata.get("phone_number_id") if isinstance(metadata, dict) else None
            if not account_id:
                continue
            names = dict(
                _each(
                    value.get("contacts"),
                    lambda c: (c["wa_id"], c.get("profile", {}).get("name", "")),
                )
            )
            events += _each(value.get("messages"), partial(_inbound, account_id, names))
            events += _each(value.get("statuses"), partial(_status, account_id))
    return events


def _at_ms(timestamp) -> datetime:
    raw = int(timestamp)
    return datetime.fromtimestamp(raw / 1000 if raw > 10_000_000_000 else raw, tz=UTC)


MAX_PROVIDER_ID_LEN = 200


def _valid_mid(value) -> str | None:
    if isinstance(value, str) and 0 < len(value) <= MAX_PROVIDER_ID_LEN and "\x00" not in value:
        return value
    return None


def _sanitize_text(value) -> str:
    if value is None:
        return ""
    return str(value).replace("\x00", "")


def _messaging_event(entry_id: str, entry_time, item: dict) -> list[InboundMessage | StatusUpdate]:
    if not isinstance(item, dict):
        return []
    account_id = (item.get("recipient") or {}).get("id") or entry_id
    sender_id = (item.get("sender") or {}).get("id")
    if not account_id:
        return []

    if isinstance(item.get("delivery"), dict):
        delivery = item["delivery"]
        ts = item.get("timestamp") or delivery.get("watermark") or entry_time
        if ts is None:
            return []
        occurred_at = _at_ms(ts)
        mids = delivery.get("mids")
        if not isinstance(mids, list):
            return []
        return [
            StatusUpdate(
                account_id=str(account_id),
                provider_message_id=valid_mid,
                event_type="DELIVERED",
                occurred_at=occurred_at,
            )
            for mid in mids
            if (valid_mid := _valid_mid(mid)) is not None
        ]

    if isinstance(item.get("read"), dict):
        read_obj = item["read"]
        ts = item.get("timestamp") or read_obj.get("watermark") or entry_time
        if ts is None:
            return []
        occurred_at = _at_ms(ts)
        read_mid = _valid_mid(read_obj.get("mid"))
        if read_mid is not None:
            return [
                StatusUpdate(
                    account_id=str(account_id),
                    provider_message_id=read_mid,
                    event_type="READ",
                    occurred_at=occurred_at,
                )
            ]
        watermark = read_obj.get("watermark")
        valid_sender = _valid_mid(str(sender_id)) if sender_id else None
        if watermark is not None and valid_sender is not None:
            return [
                StatusUpdate(
                    account_id=str(account_id),
                    provider_message_id=f"watermark:{valid_sender}:{watermark}",
                    event_type="READ",
                    occurred_at=_at_ms(watermark),
                    sender_id=valid_sender,
                    watermark=_at_ms(watermark),
                )
            ]
        return []

    occurred_at = _at_ms(item["timestamp"])

    valid_sender = _valid_mid(str(sender_id)) if sender_id else None
    if valid_sender is None:
        return []

    if isinstance(item.get("message"), dict):
        msg = item["message"]
        if msg.get("is_deleted"):
            return []
        mid = _valid_mid(msg.get("mid"))
        if mid is None:
            return []
        if msg.get("is_echo"):
            req_key = _parse_uuid(msg.get("metadata"))
            if req_key is None:
                return []
            # Echo of our own send carrying request_key metadata reconciles an ambiguous HTTP send.
            return [
                StatusUpdate(
                    account_id=valid_sender,
                    provider_message_id=mid,
                    event_type="SENT",
                    occurred_at=occurred_at,
                    request_key=req_key,
                )
            ]
        quick_reply = msg.get("quick_reply")
        attachments = msg.get("attachments")
        if isinstance(quick_reply, dict):
            kind = "INTERACTIVE_REPLY"
            body = msg.get("text") or quick_reply.get("payload") or ""
            media = None
        elif isinstance(msg.get("text"), str):
            kind, body, media = "TEXT", msg["text"], None
        elif isinstance(attachments, list) and attachments and isinstance(attachments[0], dict):
            att_type = attachments[0].get("type")
            if att_type in {"image", "audio", "video", "file"}:
                kind, body, media = "MEDIA", "", {"type": att_type}
            else:
                kind, body, media = "UNSUPPORTED", "", None
        else:
            kind, body, media = "UNSUPPORTED", "", None
        return [
            InboundMessage(
                account_id=str(account_id),
                sender_id=valid_sender,
                provider_message_id=mid,
                sent_at=occurred_at,
                kind=kind,
                body=_sanitize_text(body),
                media=media,
            )
        ]

    if isinstance(item.get("postback"), dict):
        postback = item["postback"]
        mid = _valid_mid(postback.get("mid"))
        if mid is None:
            return []
        body = postback.get("title") or postback.get("payload") or ""
        return [
            InboundMessage(
                account_id=str(account_id),
                sender_id=valid_sender,
                provider_message_id=mid,
                sent_at=occurred_at,
                kind="INTERACTIVE_REPLY",
                body=_sanitize_text(body),
            )
        ]

    return []


def _parse_messaging_object(
    payload: dict, *, expected_object: str
) -> list[InboundMessage | StatusUpdate]:
    if not isinstance(payload, dict) or payload.get("object") != expected_object:
        return []
    events: list[InboundMessage | StatusUpdate] = []
    for entry in payload.get("entry") if isinstance(payload.get("entry"), list) else []:
        if not isinstance(entry, dict):
            continue
        entry_id = str(entry.get("id") or "")
        entry_time = entry.get("time")
        for batch in _each(entry.get("messaging"), partial(_messaging_event, entry_id, entry_time)):
            events.extend(batch)
    return events


def parse_live_instagram(payload: dict) -> list[InboundMessage | StatusUpdate]:
    """Normalizes an Instagram Messaging webhook (`object="instagram"`)."""
    return _parse_messaging_object(payload, expected_object="instagram")


def parse_live_messenger(payload: dict) -> list[InboundMessage | StatusUpdate]:
    """Normalizes a Facebook Messenger webhook (`object="page"`, `messaging[]` only; ignores
    non-messaging Page changes such as `leadgen`)."""
    return _parse_messaging_object(payload, expected_object="page")


def parse_meta_webhook(
    payload: dict, *, provider: str | None = None
) -> list[InboundMessage | StatusUpdate]:
    if provider == "WHATSAPP":
        return parse_whatsapp(payload)
    if provider == "INSTAGRAM":
        return parse_live_instagram(payload)
    if provider == "MESSENGER":
        return parse_live_messenger(payload)
    return parse_whatsapp(payload) or parse_live_instagram(payload) or parse_live_messenger(payload)


def _instagram_inbound(account_id: str, received_at: datetime, item: dict) -> InboundMessage | None:
    """Normalize one deliberately small mock Instagram Messaging event.

    The mock contract accepts inbound text only.  Echoes are confirmations of an outbound
    write, not a second inbound message; unsupported content becomes an inert placeholder and
    never persists its raw provider payload.
    """
    if item.get("message", {}).get("is_echo"):
        return None
    sender = item["sender"]
    message = item["message"]
    sender_id = sender["id"]
    message_id = message["mid"]
    if not _nonempty_identifier(sender_id) or not _nonempty_identifier(message_id):
        return None
    sent_at = datetime.fromtimestamp(int(item["timestamp"]) / 1000, tz=UTC)
    if sent_at > received_at:
        return None
    text = message.get("text")
    sender_name = sender.get("username", "")
    if not isinstance(sender_name, str):
        sender_name = ""
    if isinstance(text, str):
        return InboundMessage(
            account_id=account_id,
            sender_id=sender_id,
            provider_message_id=message_id,
            sent_at=sent_at,
            kind="TEXT",
            body=text,
            sender_name=sender_name,
        )
    return InboundMessage(
        account_id=account_id,
        sender_id=sender_id,
        provider_message_id=message_id,
        sent_at=sent_at,
        kind="UNSUPPORTED",
        body="Conteúdo não suportado.",
        sender_name=sender_name,
    )


def parse_instagram(payload: dict, *, received_at: datetime | None = None) -> list[InboundMessage]:
    """Normalize the mock Instagram inbound shape without any live Meta integration.

    `entry.id` is the configured professional account and `sender.id` is the stable,
    provider-scoped participant identifier.  A username is presentation metadata only.
    """
    if not isinstance(payload, dict) or payload.get("object") != "instagram":
        return []
    events: list[InboundMessage] = []
    received_at = received_at or datetime.now(UTC)
    for entry in _each(payload.get("entry"), lambda entry: entry):
        account_id = entry.get("id") if isinstance(entry, dict) else None
        if not _nonempty_identifier(account_id):
            continue
        events += _each(
            entry.get("messaging"), partial(_instagram_inbound, account_id, received_at)
        )
    return events


def _messenger_inbound(account_id: str, received_at: datetime, item: dict) -> InboundMessage | None:
    """Normalize one deliberately small mock Messenger Page event."""
    if item.get("message", {}).get("is_echo"):
        return None
    recipient = item.get("recipient")
    if not isinstance(recipient, dict) or recipient.get("id") != account_id:
        return None
    sender = item["sender"]
    message = item["message"]
    sender_id = sender["id"]
    message_id = message["mid"]
    if not _nonempty_identifier(sender_id) or not _nonempty_identifier(message_id):
        return None
    sent_at = datetime.fromtimestamp(int(item["timestamp"]) / 1000, tz=UTC)
    if sent_at > received_at:
        return None
    text = message.get("text")
    sender_name = sender.get("name", "")
    if not isinstance(sender_name, str):
        sender_name = ""
    if isinstance(text, str):
        return InboundMessage(
            account_id=account_id,
            sender_id=sender_id,
            provider_message_id=message_id,
            sent_at=sent_at,
            kind="TEXT",
            body=text,
            sender_name=sender_name,
        )
    return InboundMessage(
        account_id=account_id,
        sender_id=sender_id,
        provider_message_id=message_id,
        sent_at=sent_at,
        kind="UNSUPPORTED",
        body="Conteúdo não suportado.",
        sender_name=sender_name,
    )


def parse_messenger(payload: dict, *, received_at: datetime | None = None) -> list[InboundMessage]:
    """Normalize the mock Page-scoped Messenger shape without a live Meta connection."""
    if not isinstance(payload, dict) or payload.get("object") != "page":
        return []
    events: list[InboundMessage] = []
    received_at = received_at or datetime.now(UTC)
    for entry in _each(payload.get("entry"), lambda entry: entry):
        account_id = entry.get("id") if isinstance(entry, dict) else None
        if not _nonempty_identifier(account_id):
            continue
        events += _each(
            entry.get("messaging"), partial(_messenger_inbound, account_id, received_at)
        )
    return events


class MessagingProvider(Protocol):
    supports_idempotent_retry: bool

    def parse_webhook(
        self, payload: dict, *, provider: str | None = None
    ) -> list[InboundMessage | StatusUpdate]: ...

    def send_text(
        self,
        *,
        account_id: str,
        recipient_id: str,
        body: str,
        request_key: uuid.UUID,
        last_inbound_at: datetime | None,
        provider: str = "WHATSAPP",
    ) -> SentMessage: ...

    def send_template(
        self,
        *,
        account_id: str,
        recipient_id: str,
        template_name: str,
        language: str,
        parameters: list[str],
        request_key: uuid.UUID,
    ) -> SentMessage: ...


class LeadsProvider(Protocol):
    def fetch_lead(self, *, leadgen_id: str) -> MetaLead: ...


class FakeMessaging:
    """In-memory MessagingProvider. Webhooks use the real Meta shapes, so tests and the
    dev seed exercise the same parsers as production."""

    supports_idempotent_retry = True

    def __init__(self, now=lambda: datetime.now(UTC)):
        self.now = now
        self.sent: dict[uuid.UUID, SentMessage] = {}
        self.outbox: list[dict] = []

    def parse_webhook(self, payload, *, provider: str | None = None):
        return parse_meta_webhook(payload, provider=provider)

    def _send(self, request_key, record):
        if request_key not in self.sent:
            self.sent[request_key] = SentMessage(f"fake.{uuid.uuid4().hex[:16]}", self.now())
            self.outbox.append(record)
        return self.sent[request_key]

    def send_text(
        self,
        *,
        account_id,
        recipient_id,
        body,
        request_key,
        last_inbound_at,
        provider: str = "WHATSAPP",
    ):
        if request_key in self.sent:  # a retry returns the original, even outside the window
            return self.sent[request_key]
        if last_inbound_at is None or self.now() - last_inbound_at > CUSTOMER_WINDOW:
            raise ProviderRejected("outside the customer window")
        record = {"to": recipient_id, "body": body}
        if provider != "WHATSAPP":
            record["provider"] = provider
        return self._send(request_key, record)

    def send_template(
        self, *, account_id, recipient_id, template_name, language, parameters, request_key
    ):
        return self._send(
            request_key,
            {
                "to": recipient_id,
                "template": template_name,
                "language": language,
                "parameters": list(parameters),
            },
        )


class FakeInstagramMessaging(FakeMessaging):
    """Dedicated mock-only Instagram adapter; no live Meta client or network call exists."""

    def __init__(
        self,
        now=lambda: datetime.now(UTC),
        access_profile: InstagramAccessProfile | None = None,
        history_availability: InstagramHistoryAvailability = (
            InstagramHistoryAvailability.UNAVAILABLE
        ),
    ):
        super().__init__(now=now)
        self.access_profile = access_profile or InstagramAccessProfile(
            account_type=InstagramAccountType.PROFESSIONAL,
            message_permission=InstagramMessagePermission.GRANTED,
        )
        self.history_availability = history_availability

    def readiness(self) -> InstagramReadiness:
        return evaluate_instagram_readiness(self.access_profile)

    def history_report(self) -> InstagramHistoryReport:
        return report_instagram_history(self.history_availability)

    def parse_webhook(self, payload, *, provider: str | None = None):
        if provider not in (None, "INSTAGRAM") or not self.readiness().text_inbound_available:
            return []
        return parse_instagram(payload, received_at=self.now())

    def send_text(self, *, last_inbound_at, **kwargs):
        request_key = kwargs["request_key"]
        if request_key in self.sent:
            return self.sent[request_key]
        evaluation = evaluate_instagram_reply(
            InstagramReplyRequest(
                readiness=self.readiness(),
                qualifying_inbound_at=[] if last_inbound_at is None else [last_inbound_at],
                action=InstagramAction.TEXT_REPLY,
                evaluated_at=self.now(),
            )
        )
        if evaluation.decision != InstagramReplyDecision.ALLOWED:
            raise InstagramReplyRejected(evaluation.readiness_reason or evaluation.decision)
        return self._send(request_key, {"to": kwargs["recipient_id"], "body": kwargs["body"]})

    def send_template(self, **kwargs):
        raise InstagramReplyRejected(InstagramReplyDecision.UNSUPPORTED_ACTION)


class FakeMessengerMessaging(FakeMessaging):
    """Dedicated mock Page adapter; it never makes a Meta network request."""

    def __init__(
        self,
        now=lambda: datetime.now(UTC),
        access_profile: MessengerAccessProfile | None = None,
    ):
        super().__init__(now=now)
        self.access_profile = access_profile or MessengerAccessProfile(
            page_availability=MessengerPageAvailability.SELECTED,
            message_permission=MessengerMessagePermission.GRANTED,
        )

    def readiness(self) -> MessengerReadiness:
        return evaluate_messenger_readiness(self.access_profile)

    def parse_webhook(self, payload, *, provider: str | None = None):
        if provider not in (None, "MESSENGER") or not self.readiness().text_inbound_available:
            return []
        return parse_messenger(payload, received_at=self.now())

    def send_text(self, *, last_inbound_at, **kwargs):
        request_key = kwargs["request_key"]
        if request_key in self.sent:
            return self.sent[request_key]
        evaluation = evaluate_messenger_reply(
            MessengerReplyRequest(
                readiness=self.readiness(),
                page_id=kwargs["account_id"],
                participant_id=kwargs["recipient_id"],
                inbounds=(
                    []
                    if last_inbound_at is None
                    else [
                        MessengerInbound(
                            page_id=kwargs["account_id"],
                            participant_id=kwargs["recipient_id"],
                            sent_at=last_inbound_at,
                        )
                    ]
                ),
                action=MessengerAction.TEXT_REPLY,
                evaluated_at=self.now(),
            )
        )
        if evaluation.decision is not MessengerReplyDecision.ALLOWED:
            raise MessengerReplyRejected(evaluation.readiness_reason or evaluation.decision)
        return self._send(request_key, {"to": kwargs["recipient_id"], "body": kwargs["body"]})

    def send_template(self, **kwargs):
        raise MessengerReplyRejected(MessengerReplyDecision.UNSUPPORTED_ACTION)


class FakeLeads:
    """In-memory LeadsProvider; tests and the dev seed add leads to `leads`."""

    def __init__(self):
        self.leads: dict[str, MetaLead] = {}

    def fetch_lead(self, *, leadgen_id):
        if leadgen_id not in self.leads:
            raise ProviderNotFound(leadgen_id)
        return self.leads[leadgen_id]


@dataclass(frozen=True)
class CampaignInsight:
    """Meta's numbers for one campaign over a date range (RF-29)."""

    campaign_id: str
    spend_cents: int
    reach: int
    clicks: int


class AdsProvider(Protocol):
    def campaign_insights(
        self, *, campaign_ids: list[str], start: date, end: date
    ) -> list[CampaignInsight]: ...


class FakeAds:
    """In-memory AdsProvider. `add_day` records one campaign's numbers for one day; queries add
    up the days inside [start, end], like Meta's insights with a date range."""

    def __init__(self):
        self.days: dict[tuple[str, date], CampaignInsight] = {}

    def add_day(self, *, day: date, insight: CampaignInsight) -> None:
        self.days[(insight.campaign_id, day)] = insight

    def campaign_insights(self, *, campaign_ids, start, end):
        totals = []
        for campaign_id in campaign_ids:
            days = [i for (c, d), i in self.days.items() if c == campaign_id and start <= d <= end]
            if days:
                totals.append(
                    CampaignInsight(
                        campaign_id,
                        spend_cents=sum(i.spend_cents for i in days),
                        reach=sum(i.reach for i in days),
                        clicks=sum(i.clicks for i in days),
                    )
                )
        return totals
