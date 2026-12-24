"""Meta Graph API REST adapter for live messaging (TEE-57).

Secrets are supplied server-side from the environment, never returned or logged (R-SECRETS, R-PII).
A fixed HTTPS host (`graph.facebook.com`) and no redirect following keep credentials on Meta's
origin (R-SECURITY). Meta's Graph API has no server-side idempotency key, so
`supports_idempotent_retry` is False and `apps.messaging.services` claims each live send
atomically in Postgres before calling the provider (R-PROVIDER-WRITES).
"""

import http.client
import json
import re
import uuid
from datetime import UTC, datetime
from urllib.parse import quote

from .errors import ProviderError, ProviderRejected, ProviderUnavailable
from .meta import CUSTOMER_WINDOW, SentMessage, parse_meta_webhook

GRAPH_HOST = "graph.facebook.com"
GRAPH_VERSION_RE = re.compile(r"^v[0-9]+\.[0-9]+$", re.ASCII)
UNSAFE_HEADER_RE = re.compile(r"[\x00-\x1f\x7f]")
MAX_PROVIDER_MESSAGE_ID_LEN = 200


class MetaAuthorizationRequired(ProviderRejected):
    code = "meta_authorization_required"


class MetaNotConfigured(ProviderError):
    code = "meta_not_configured"


def _exchange(
    host: str,
    method: str,
    path: str,
    headers: dict[str, str],
    body: bytes | None,
    *,
    keep_refusals: bool = False,
) -> tuple[int, bytes | None]:
    # Fixed HTTPS host and no redirect following keep the bearer token on Meta's origin.
    connection = http.client.HTTPSConnection(host, timeout=10)
    try:
        try:
            connection.connect()
        except (OSError, http.client.HTTPException) as error:
            raise ProviderUnavailable(dispatched=False) from error
        connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        status = response.status
        if status in {401, 403, 429} and not keep_refusals:
            return status, None
        try:
            return status, response.read()
        except (OSError, http.client.HTTPException) as error:
            if 400 <= status < 500:
                return status, None
            raise ProviderUnavailable() from error
    except ProviderUnavailable:
        raise
    except (OSError, http.client.HTTPException) as error:
        raise ProviderUnavailable() from error
    finally:
        connection.close()


def _is_oauth_error(raw: bytes | None) -> bool:
    if not raw:
        return False
    try:
        parsed = json.loads(raw)
    except (ValueError, RecursionError):
        return False
    error = parsed.get("error") if isinstance(parsed, dict) else None
    if not isinstance(error, dict):
        return False
    return error.get("code") == 190


class MetaMessaging:
    """Live WhatsApp Cloud API client implementing `MessagingProvider`."""

    supports_idempotent_retry = False

    def __init__(
        self,
        *,
        access_token: str,
        graph_version: str = "v22.0",
        page_id: str = "",
        page_access_token: str = "",
        now=lambda: datetime.now(UTC),
    ):
        self.access_token = access_token.strip()
        self.graph_version = graph_version.strip() or "v22.0"
        self.page_id = page_id.strip()
        self.page_access_token = page_access_token.strip()
        self.now = now

    def parse_webhook(self, payload: dict, *, provider: str | None = None):
        return parse_meta_webhook(payload, provider=provider)

    def _post(self, path: str, payload: dict, *, token: str | None = None) -> dict:
        bearer = (token if token is not None else self.access_token).strip()
        if (
            not bearer
            or UNSAFE_HEADER_RE.search(bearer)
            or not bearer.isascii()
            or not GRAPH_VERSION_RE.match(self.graph_version)
        ):
            raise MetaNotConfigured()
        headers = {
            "Authorization": f"Bearer {bearer}",
            "Content-Type": "application/json",
        }
        status, raw = _exchange(
            GRAPH_HOST,
            "POST",
            f"/{self.graph_version}/{path}",
            headers,
            json.dumps(payload).encode(),
        )
        if status in {401, 403}:
            raise MetaAuthorizationRequired()
        if status == 429:
            raise ProviderUnavailable(dispatched=False)
        if status >= 500:
            raise ProviderUnavailable()
        if not 200 <= status < 300:
            if _is_oauth_error(raw):
                raise MetaAuthorizationRequired()
            raise ProviderRejected()
        try:
            body = json.loads(raw) if raw else {}
        except (ValueError, RecursionError) as error:
            raise ProviderUnavailable() from error
        if not isinstance(body, dict):
            raise ProviderUnavailable()
        return body

    def _validate_message_id(self, message_id) -> str:
        if isinstance(message_id, str):
            cleaned = message_id.strip()
            if 0 < len(cleaned) <= MAX_PROVIDER_MESSAGE_ID_LEN and "\x00" not in cleaned:
                try:
                    cleaned.encode("utf-8")
                except UnicodeEncodeError:
                    pass
                else:
                    return cleaned
        raise ProviderUnavailable()

    def _extract_whatsapp_id(self, body: dict) -> str:
        messages = body.get("messages")
        if isinstance(messages, list) and messages and isinstance(messages[0], dict):
            return self._validate_message_id(messages[0].get("id"))
        raise ProviderUnavailable()

    def send_text(
        self,
        *,
        account_id: str,
        recipient_id: str,
        body: str,
        request_key: uuid.UUID,
        last_inbound_at: datetime | None,
        provider: str = "WHATSAPP",
    ) -> SentMessage:
        if last_inbound_at is None or self.now() - last_inbound_at >= CUSTOMER_WINDOW:
            raise ProviderRejected("outside the customer window")
        encoded_account = quote(account_id, safe="")
        if provider in {"INSTAGRAM", "MESSENGER"}:
            target_id = (self.page_id or "me") if provider == "INSTAGRAM" else account_id
            encoded_target = quote(target_id, safe="")
            bearer = self.page_access_token or self.access_token
            response = self._post(
                f"{encoded_target}/messages",
                {
                    "recipient": {"id": recipient_id},
                    "messaging_type": "RESPONSE",
                    "message": {"text": body, "metadata": str(request_key)},
                },
                token=bearer,
            )
            return SentMessage(
                provider_message_id=self._validate_message_id(response.get("message_id")),
                sent_at=self.now(),
            )
        response = self._post(
            f"{encoded_account}/messages",
            {
                "messaging_product": "whatsapp",
                "recipient_type": "individual",
                "to": recipient_id,
                "type": "text",
                "text": {"preview_url": False, "body": body},
                "biz_opaque_callback_data": str(request_key),
            },
        )
        return SentMessage(
            provider_message_id=self._extract_whatsapp_id(response),
            sent_at=self.now(),
        )

    def send_template(
        self,
        *,
        account_id: str,
        recipient_id: str,
        template_name: str,
        language: str,
        parameters: list[str],
        request_key: uuid.UUID,
    ) -> SentMessage:
        encoded_account = quote(account_id, safe="")
        template: dict = {
            "name": template_name,
            "language": {"code": language},
        }
        if parameters:
            template["components"] = [
                {
                    "type": "body",
                    "parameters": [{"type": "text", "text": value} for value in parameters],
                }
            ]
        response = self._post(
            f"{encoded_account}/messages",
            {
                "messaging_product": "whatsapp",
                "recipient_type": "individual",
                "to": recipient_id,
                "type": "template",
                "template": template,
                "biz_opaque_callback_data": str(request_key),
            },
        )
        return SentMessage(
            provider_message_id=self._extract_whatsapp_id(response),
            sent_at=self.now(),
        )
