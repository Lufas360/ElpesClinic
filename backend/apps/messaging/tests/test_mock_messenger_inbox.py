"""End-to-end contract proof for the fictional Messenger provider and shared inbox."""

import hashlib
import hmac
import json
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from apps.integrations import providers
from apps.integrations.meta import FakeMessengerMessaging
from apps.messaging.models import ChannelAccount, Message, WebhookDelivery
from apps.messaging.tasks import process_webhook as process_webhook_task

pytestmark = pytest.mark.django_db

NOW = datetime(2026, 9, 24, 9, 0, tzinfo=UTC)
INBOUND_AT = NOW - timedelta(minutes=1)
SECRET = "fictional-messenger-test-secret"


@pytest.fixture(autouse=True)
def app_secret(settings):
    settings.META_APP_SECRET = SECRET


@pytest.fixture
def fake_provider(monkeypatch):
    provider = FakeMessengerMessaging(now=lambda: NOW)
    monkeypatch.setattr(providers, "messaging", lambda provider_name=None: provider)
    return provider


def signed_messenger_event() -> bytes:
    return json.dumps(
        {
            "object": "page",
            "entry": [
                {
                    "id": "page-fictional-proof",
                    "messaging": [
                        {
                            "sender": {
                                "id": "messenger-participant-fictional-proof",
                                "name": "Participante fictício",
                            },
                            "recipient": {"id": "page-fictional-proof"},
                            "timestamp": str(int(INBOUND_AT.timestamp() * 1000)),
                            "message": {
                                "mid": "ms-mid-integrated-proof-1",
                                "text": "Mensagem fictícia do Messenger.",
                                "is_echo": False,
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


def test_fictional_messenger_event_reaches_the_persisted_inbox_and_reply_contract(
    client, staff_client, staff, fake_provider
):
    ChannelAccount.objects.create(
        provider="MESSENGER", external_account_id="page-fictional-proof", label="Página fictícia"
    )
    body = signed_messenger_event()
    received = client.post(
        "/api/v1/webhooks/meta/messenger",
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
        conversation["display_name"],
        conversation["unread_count"],
    ) == (
        "MESSENGER",
        "Participante fictício",
        1,
    )
    claimed = staff_client.post(
        f"/api/v1/conversations/{conversation['id']}/claim",
        {"assignment_version": conversation["assignment_version"]},
        content_type="application/json",
    )
    assert claimed.status_code == 200
    replied = staff_client.post(
        f"/api/v1/conversations/{conversation['id']}/messages",
        {"body": "Resposta fictícia pelo Messenger.", "client_request_key": str(uuid.uuid4())},
        content_type="application/json",
    )
    assert (replied.status_code, replied.json()["state"]) == (201, "SENT")
    assert fake_provider.outbox == [
        {
            "to": "messenger-participant-fictional-proof",
            "body": "Resposta fictícia pelo Messenger.",
        }
    ]

    replay_payload = json.loads(body)
    replay_payload["fictional_replay_nonce"] = "same-provider-message-different-delivery"
    replay_body = json.dumps(replay_payload, separators=(",", ":")).encode()
    replayed = client.post(
        "/api/v1/webhooks/meta/messenger",
        replay_body,
        content_type="application/json",
        HTTP_X_HUB_SIGNATURE_256=signature(replay_body),
    )
    assert replayed.status_code == 200
    replay_delivery = WebhookDelivery.objects.exclude(id=delivery.id).get()
    process_webhook_task.call(str(replay_delivery.id))
    assert Message.objects.filter(direction=Message.Direction.INBOUND).count() == 1
    assert Message.objects.filter(direction=Message.Direction.OUTBOUND, sent_by=staff).count() == 1
