"""End-to-end contract proof for the fictional messaging provider and shared inbox."""

import hashlib
import hmac
import json
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from apps.integrations import providers
from apps.integrations.meta import FakeMessaging
from apps.messaging.models import ChannelAccount, Message, WebhookDelivery
from apps.messaging.tasks import process_webhook as process_webhook_task

pytestmark = pytest.mark.django_db

NOW = datetime(2026, 9, 24, 9, 0, tzinfo=UTC)
INBOUND_AT = NOW - timedelta(minutes=1)
SECRET = "fictional-test-secret"


@pytest.fixture(autouse=True)
def app_secret(settings):
    settings.META_APP_SECRET = SECRET


@pytest.fixture
def fake_provider(monkeypatch):
    provider = FakeMessaging(now=lambda: NOW)
    monkeypatch.setattr(providers, "messaging", lambda provider_name=None: provider)
    return provider


def signed_whatsapp_event() -> bytes:
    """A minimal, fictional inbound WhatsApp event; no real account or patient data."""
    return json.dumps(
        {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "id": "fictional-waba",
                    "changes": [
                        {
                            "field": "messages",
                            "value": {
                                "messaging_product": "whatsapp",
                                "metadata": {"phone_number_id": "fictional-phone-number-id"},
                                "contacts": [
                                    {
                                        "wa_id": "351900000001",
                                        "profile": {"name": "Contacto fictício"},
                                    }
                                ],
                                "messages": [
                                    {
                                        "from": "351900000001",
                                        "id": "wamid.fictional-inbound-1",
                                        "timestamp": str(int(INBOUND_AT.timestamp())),
                                        "type": "text",
                                        "text": {"body": "Mensagem recebida de teste."},
                                    }
                                ],
                            },
                        }
                    ],
                }
            ],
        },
        separators=(",", ":"),
    ).encode()


def signature(body: bytes) -> str:
    return "sha256=" + hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()


def test_fictional_inbound_event_reaches_the_persisted_inbox_and_reply_contract(
    client, staff_client, staff, fake_provider
):
    """Prove the worker-facing fake provider route without treating it as a live Meta proof."""
    ChannelAccount.objects.create(
        provider="WHATSAPP",
        external_account_id="fictional-phone-number-id",
        label="WhatsApp fictício",
    )
    body = signed_whatsapp_event()

    received = client.post(
        "/api/v1/webhooks/meta/whatsapp",
        body,
        content_type="application/json",
        HTTP_X_HUB_SIGNATURE_256=signature(body),
    )
    assert received.status_code == 200
    delivery = WebhookDelivery.objects.get()
    process_webhook_task.call(str(delivery.id))
    delivery.refresh_from_db()
    assert delivery.state == WebhookDelivery.State.PROCESSED

    [conversation] = staff_client.get("/api/v1/conversations").json()["results"]
    assert (
        conversation["provider"],
        conversation["unread_count"],
        conversation["link_state"],
        conversation["waiting_on"],
    ) == (
        "WHATSAPP",
        1,
        "UNLINKED",
        "CLINIC",
    )
    assert conversation["last_message"]["preview"] == "Mensagem recebida de teste."
    assert staff_client.get("/api/v1/conversations/unread").json() == {"conversations": 1}

    claimed = staff_client.post(
        f"/api/v1/conversations/{conversation['id']}/claim",
        {"assignment_version": conversation["assignment_version"]},
        content_type="application/json",
    )
    assert claimed.status_code == 200

    replied = staff_client.post(
        f"/api/v1/conversations/{conversation['id']}/messages",
        {
            "body": "Resposta fictícia da equipa.",
            "client_request_key": str(uuid.uuid4()),
        },
        content_type="application/json",
    )
    assert replied.status_code == 201
    assert (replied.json()["direction"], replied.json()["state"]) == ("OUTBOUND", "SENT")
    assert fake_provider.outbox == [{"to": "351900000001", "body": "Resposta fictícia da equipa."}]

    history = staff_client.get(f"/api/v1/conversations/{conversation['id']}/messages")
    assert [message["body"] for message in history.json()["results"]] == [
        "Resposta fictícia da equipa.",
        "Mensagem recebida de teste.",
    ]

    replay_payload = json.loads(body)
    replay_payload["fictional_replay_nonce"] = "same-provider-message-different-delivery"
    replay_body = json.dumps(replay_payload, separators=(",", ":")).encode()
    replayed = client.post(
        "/api/v1/webhooks/meta/whatsapp",
        replay_body,
        content_type="application/json",
        HTTP_X_HUB_SIGNATURE_256=signature(replay_body),
    )
    assert replayed.status_code == 200
    replay_delivery = WebhookDelivery.objects.exclude(id=delivery.id).get()
    process_webhook_task.call(str(replay_delivery.id))
    replay_delivery.refresh_from_db()
    assert replay_delivery.state == WebhookDelivery.State.PROCESSED
    assert Message.objects.filter(direction=Message.Direction.INBOUND).count() == 1
    assert Message.objects.filter(direction=Message.Direction.OUTBOUND, sent_by=staff).count() == 1
    assert staff_client.get("/api/v1/conversations/unread").json() == {"conversations": 1}
