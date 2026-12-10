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
from functools import partial
from typing import Protocol

from .errors import ProviderNotFound, ProviderRejected

CUSTOMER_WINDOW = timedelta(hours=24)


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


def parse_instagram(payload: dict) -> list[InboundMessage | StatusUpdate]:
    """Normalizes an Instagram Messaging webhook (`object="instagram"`)."""
    return _parse_messaging_object(payload, expected_object="instagram")


def parse_messenger(payload: dict) -> list[InboundMessage | StatusUpdate]:
    """Normalizes a Facebook Messenger webhook (`object="page"`, `messaging[]` only; ignores
    non-messaging Page changes such as `leadgen`)."""
    return _parse_messaging_object(payload, expected_object="page")


def parse_meta_webhook(
    payload: dict, *, provider: str | None = None
) -> list[InboundMessage | StatusUpdate]:
    if provider == "WHATSAPP":
        return parse_whatsapp(payload)
    if provider == "INSTAGRAM":
        return parse_instagram(payload)
    if provider == "MESSENGER":
        return parse_messenger(payload)
    return parse_whatsapp(payload) or parse_instagram(payload) or parse_messenger(payload)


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
        return self._send(request_key, {"to": recipient_id, "template": template_name})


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
