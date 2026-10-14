import uuid

import pytest

from apps.messaging.models import ChannelAccount, ChannelIdentity, Conversation, Message

pytestmark = pytest.mark.django_db


@pytest.fixture
def thread(contact):
    account = ChannelAccount.objects.create(
        provider="WHATSAPP", external_account_id="1", label="Receção"
    )
    identity = ChannelIdentity.objects.create(
        channel_account=account,
        external_identity_id="351910000001",
        contact=contact,
        link_state="LINKED",
    )
    conversation = Conversation.objects.create(channel_identity=identity)
    message = Message.objects.create(
        conversation=conversation, channel_account=account, direction="INBOUND", state="RECEIVED"
    )
    return {"identity": identity, "conversation": conversation, "message": message}


def test_inbox_requires_sign_in(client):
    assert client.get("/api/v1/conversations").status_code == 401


def test_inbox_rejects_unknown_filters(staff_client):
    assert staff_client.get("/api/v1/conversations", {"provider": "SMS"}).status_code == 400


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("get", "/api/v1/conversations", None),
        ("get", "/api/v1/conversations/{conversation}/messages", None),
        (
            "post",
            "/api/v1/conversations/{conversation}/messages",
            {"body": "Olá", "client_request_key": "{key}"},
        ),
        ("post", "/api/v1/conversations/{conversation}/read", None),
        (
            "post",
            "/api/v1/channel-identities/{identity}/link",
            {"contact": "{contact}", "version": 1},
        ),
        ("post", "/api/v1/channel-identities/{identity}/unlink", {"version": 1}),
        (
            "post",
            "/api/v1/messages/{message}/classify",
            {"appointment": "{key}", "reply": "CONFIRMED"},
        ),
    ],
)
def test_unbuilt_inbox_operations_answer_501(staff_client, contact, thread, method, path, body):
    values = {
        "conversation": thread["conversation"].id,
        "identity": thread["identity"].id,
        "message": thread["message"].id,
        "contact": contact.id,
        "key": uuid.uuid4(),
    }
    body = {k: v.format(**values) if isinstance(v, str) else v for k, v in (body or {}).items()}

    response = getattr(staff_client, method)(
        path.format(**values), body, content_type="application/json"
    )

    assert response.status_code == 501
    assert response.json()["error"]["code"] == "not_implemented"


@pytest.mark.parametrize(
    ("path", "body", "field"),
    [
        ("/api/v1/conversations/{conversation}/messages", {"body": "Olá"}, "client_request_key"),
        ("/api/v1/channel-identities/{identity}/link", {"contact": "x", "version": 1}, "contact"),
        (
            "/api/v1/messages/{message}/classify",
            {"appointment": "{key}", "reply": "MAYBE"},
            "reply",
        ),
    ],
)
def test_inbox_writes_validate_their_input(staff_client, thread, path, body, field):
    values = {
        "conversation": thread["conversation"].id,
        "identity": thread["identity"].id,
        "message": thread["message"].id,
        "key": uuid.uuid4(),
    }
    body = {k: v.format(**values) if isinstance(v, str) else v for k, v in body.items()}

    response = staff_client.post(path.format(**values), body, content_type="application/json")

    assert response.status_code == 400
    assert field in response.json()["error"]["details"]


def test_unknown_conversation_is_404(staff_client):
    assert staff_client.post(f"/api/v1/conversations/{uuid.uuid4()}/read").status_code == 404


def test_meta_subscription_handshake(client, settings):
    settings.META_VERIFY_TOKEN = "token-de-teste"
    params = {"hub.mode": "subscribe", "hub.challenge": "1158201444"}

    ok = client.get(
        "/api/v1/webhooks/meta/whatsapp", {**params, "hub.verify_token": "token-de-teste"}
    )
    wrong = client.get("/api/v1/webhooks/meta/whatsapp", {**params, "hub.verify_token": "outro"})

    assert (ok.status_code, ok.content) == (200, b"1158201444")
    assert wrong.status_code == 403
    assert wrong.json()["error"]["code"] == "permission_denied"


def test_handshake_fails_closed_without_a_configured_token(client, settings):
    settings.META_VERIFY_TOKEN = ""
    params = {"hub.mode": "subscribe", "hub.challenge": "1", "hub.verify_token": ""}

    assert client.get("/api/v1/webhooks/meta/whatsapp", params).status_code == 403


def test_webhooks_only_accept_known_sources(client):
    response = client.post("/api/v1/webhooks/meta/sms", b"{}", content_type="application/json")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_signed_webhook_posts_reach_the_store_contract(client):
    response = client.post(
        "/api/v1/webhooks/meta/whatsapp",
        b"{}",
        content_type="application/json",
        HTTP_X_HUB_SIGNATURE_256="sha256=00",
    )

    assert response.status_code == 501


def test_an_invalid_signature_is_403_in_the_shared_format(client, monkeypatch):
    from apps.messaging import services

    monkeypatch.setattr(services, "store_webhook", lambda **kwargs: None)

    response = client.post("/api/v1/webhooks/meta/whatsapp", b"{}", content_type="application/json")

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "permission_denied"


@pytest.mark.parametrize(
    ("source", "provider"),
    [("whatsapp", "META_WHATSAPP"), ("instagram", "META_INSTAGRAM"), ("leadgen", "META_LEADGEN")],
)
def test_webhook_posts_hand_the_raw_body_and_signature_to_the_store(
    client, monkeypatch, source, provider
):
    from apps.messaging import services

    calls = []
    monkeypatch.setattr(
        services, "store_webhook", lambda **kwargs: calls.append(kwargs) or object()
    )
    body = b'{"entry": [{"id": "1"}]}'

    response = client.post(
        f"/api/v1/webhooks/meta/{source}",
        body,
        content_type="application/json",
        HTTP_X_HUB_SIGNATURE_256="sha256=abc",
    )

    assert response.status_code == 200
    assert calls == [{"provider": provider, "body": body, "signature": "sha256=abc"}]
