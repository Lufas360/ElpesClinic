import http.client
import json
import socket
import threading
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from django.db import close_old_connections
from django.test import override_settings
from django.utils import timezone

from apps.accounts.models import User
from apps.integrations import meta_client, providers
from apps.integrations.errors import ProviderError, ProviderRejected, ProviderUnavailable
from apps.integrations.meta import CUSTOMER_WINDOW, InboundMessage, StatusUpdate
from apps.messaging.models import (
    ChannelAccount,
    ChannelIdentity,
    Conversation,
    Message,
    MessageEvent,
    Provider,
    WebhookDelivery,
)
from apps.messaging.services import process_webhook, send_message

FROZEN_NOW = datetime(2026, 9, 24, 10, 0, tzinfo=UTC)


def _encode_body(body) -> bytes:
    if isinstance(body, bytes):
        return body
    if isinstance(body, str):
        return body.encode()
    return json.dumps(body).encode()


def client(monkeypatch, responses, *, configured: bool = True, graph_version: str = "v22.0"):
    from apps.integrations import meta_client

    calls = []
    queue = list(responses)

    def exchange(host, method, path, headers, body):
        calls.append((host, method, path, headers, body))
        assert queue, "Unexpected provider request"
        outcome = queue.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        status_code, payload = outcome
        return status_code, _encode_body(payload)

    monkeypatch.setattr(meta_client, "_exchange", exchange)
    return (
        meta_client.MetaMessaging(
            access_token="fictional-meta-token" if configured else "",
            graph_version=graph_version,
            now=lambda: FROZEN_NOW,
        ),
        calls,
    )


def _stub_https_connection(
    monkeypatch, *, status=200, body=b"{}", error=None, read_error=None, connect_error=None
):
    recorded = {}

    class FakeResponse:
        def __init__(self):
            self.status = status

        def read(self):
            recorded["read_called"] = True
            if read_error is not None:
                raise read_error
            return body

    class FakeConnection:
        def __init__(self, host, timeout=None):
            recorded["host"] = host
            recorded["timeout"] = timeout
            recorded["closed"] = False
            recorded["read_called"] = False
            recorded["request_called"] = False

        def connect(self):
            if connect_error is not None:
                raise connect_error

        def request(self, method, path, body=None, headers=None):
            recorded["request_called"] = True
            recorded["method"] = method
            recorded["path"] = path
            if error is not None:
                raise error

        def getresponse(self):
            return FakeResponse()

        def close(self):
            recorded["closed"] = True

    monkeypatch.setattr(http.client, "HTTPSConnection", FakeConnection)
    return recorded


def test_live_messaging_requires_configuration_before_network(monkeypatch):
    provider, calls = client(monkeypatch, [], configured=False)
    with pytest.raises(ProviderError) as exc:
        provider.send_text(
            account_id="999888777",
            recipient_id="351910000001",
            body="Bom dia",
            request_key=uuid.uuid4(),
            last_inbound_at=FROZEN_NOW,
        )
    assert exc.value.code == "meta_not_configured"
    assert calls == []


def test_invalid_graph_version_does_not_break_inbound_webhook_parsing(monkeypatch):
    provider, calls = client(monkeypatch, [], graph_version="22.0")
    events = provider.parse_webhook(
        {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "changes": [
                        {
                            "field": "messages",
                            "value": {
                                "metadata": {"phone_number_id": "999888777"},
                                "contacts": [
                                    {"wa_id": "351910000001", "profile": {"name": "Mariana"}}
                                ],
                                "messages": [
                                    {
                                        "from": "351910000001",
                                        "id": "wamid.in1",
                                        "timestamp": "1790244000",
                                        "type": "text",
                                        "text": {"body": "Bom dia"},
                                    }
                                ],
                            },
                        }
                    ]
                }
            ],
        }
    )
    assert len(events) == 1
    assert isinstance(events[0], InboundMessage)
    with pytest.raises(ProviderError) as exc:
        provider.send_text(
            account_id="999888777",
            recipient_id="351910000001",
            body="Bom dia",
            request_key=uuid.uuid4(),
            last_inbound_at=FROZEN_NOW,
        )
    assert exc.value.code == "meta_not_configured"
    assert calls == []


def test_whatsapp_send_text_posts_to_graph_api_and_encodes_account_id(monkeypatch):
    provider, calls = client(
        monkeypatch,
        [(200, {"messaging_product": "whatsapp", "messages": [{"id": "wamid.live123"}]})],
    )
    key = uuid.uuid4()
    sent = provider.send_text(
        account_id="12345/evil",
        recipient_id="351910000001",
        body="Confirmamos a sua consulta.",
        request_key=key,
        last_inbound_at=FROZEN_NOW,
    )
    assert sent.provider_message_id == "wamid.live123"
    assert sent.sent_at == FROZEN_NOW
    assert len(calls) == 1
    host, method, path, headers, raw_body = calls[0]
    assert host == "graph.facebook.com"
    assert method == "POST"
    assert path == "/v22.0/12345%2Fevil/messages"
    assert headers["Authorization"] == "Bearer fictional-meta-token"
    assert headers["Content-Type"] == "application/json"
    payload = json.loads(raw_body.decode())
    assert payload == {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": "351910000001",
        "type": "text",
        "text": {"preview_url": False, "body": "Confirmamos a sua consulta."},
        "biz_opaque_callback_data": str(key),
    }


@pytest.mark.parametrize(
    "last_inbound_at",
    [
        None,
        FROZEN_NOW - CUSTOMER_WINDOW,
        FROZEN_NOW - CUSTOMER_WINDOW - timedelta(seconds=1),
    ],
)
def test_whatsapp_send_text_enforces_customer_window_before_network(monkeypatch, last_inbound_at):
    provider, calls = client(monkeypatch, [])
    with pytest.raises(ProviderRejected):
        provider.send_text(
            account_id="999888777",
            recipient_id="351910000001",
            body="Fora da janela",
            request_key=uuid.uuid4(),
            last_inbound_at=last_inbound_at,
        )
    assert calls == []


def test_whatsapp_send_template_posts_parameters(monkeypatch):
    provider, calls = client(
        monkeypatch,
        [(200, {"messages": [{"id": "wamid.tpl456"}]})],
    )
    key = uuid.uuid4()
    sent = provider.send_template(
        account_id="999888777",
        recipient_id="351910000002",
        template_name="confirmacao_consulta",
        language="pt_PT",
        parameters=["Mariana", "11:30"],
        request_key=key,
    )
    assert sent.provider_message_id == "wamid.tpl456"
    payload = json.loads(calls[0][4].decode())
    assert payload == {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": "351910000002",
        "type": "template",
        "template": {
            "name": "confirmacao_consulta",
            "language": {"code": "pt_PT"},
            "components": [
                {
                    "type": "body",
                    "parameters": [
                        {"type": "text", "text": "Mariana"},
                        {"type": "text", "text": "11:30"},
                    ],
                }
            ],
        },
        "biz_opaque_callback_data": str(key),
    }


def test_whatsapp_send_template_without_parameters_omits_components(monkeypatch):
    provider, calls = client(
        monkeypatch,
        [(200, {"messages": [{"id": "wamid.tpl789"}]})],
    )
    provider.send_template(
        account_id="999888777",
        recipient_id="351910000002",
        template_name="hello_world",
        language="en_US",
        parameters=[],
        request_key=uuid.uuid4(),
    )
    payload = json.loads(calls[0][4].decode())
    assert "components" not in payload["template"]


@pytest.mark.parametrize(
    ("status_code", "payload", "expected_error", "expected_code"),
    [
        (401, {"error": {"message": "fail"}}, ProviderRejected, "meta_authorization_required"),
        (403, {"error": {"message": "fail"}}, ProviderRejected, "meta_authorization_required"),
        (
            400,
            {"error": {"code": 190, "type": "OAuthException", "message": "expired"}},
            ProviderRejected,
            "meta_authorization_required",
        ),
        (
            400,
            {"error": {"code": 131047, "message": "outside window"}},
            ProviderRejected,
            "provider_rejected",
        ),
        (429, {"error": {"message": "rate limit"}}, ProviderUnavailable, "provider_unavailable"),
        (500, {"error": {"message": "server error"}}, ProviderUnavailable, "provider_unavailable"),
        (503, {"error": {"message": "unavailable"}}, ProviderUnavailable, "provider_unavailable"),
    ],
)
def test_whatsapp_send_maps_http_errors_honestly(
    monkeypatch, status_code, payload, expected_error, expected_code
):
    provider, _ = client(monkeypatch, [(status_code, payload)])
    with pytest.raises(expected_error) as exc:
        provider.send_text(
            account_id="999888777",
            recipient_id="351910000001",
            body="Olá",
            request_key=uuid.uuid4(),
            last_inbound_at=FROZEN_NOW,
        )
    assert exc.value.code == expected_code


@pytest.mark.parametrize(
    "bad_body",
    [
        {},
        {"messages": []},
        {"messages": [{}]},
        {"messages": [{"id": ""}]},
        {"messages": [{"id": "w" * 201}]},
        {"messages": [{"id": "wamid.\x00bad"}]},
        '{"messages": [{"id": "wamid.\\ud800bad"}]}',
    ],
)
def test_whatsapp_send_missing_message_id_is_ambiguous_unavailable(monkeypatch, bad_body):
    provider, _ = client(monkeypatch, [(200, bad_body)])
    with pytest.raises(ProviderUnavailable):
        provider.send_text(
            account_id="999888777",
            recipient_id="351910000001",
            body="Olá",
            request_key=uuid.uuid4(),
            last_inbound_at=FROZEN_NOW,
        )


def test_transport_timeout_maps_to_unavailable_and_closes_connection(monkeypatch):
    from apps.integrations.meta_client import MetaMessaging

    recorded = _stub_https_connection(monkeypatch, error=TimeoutError("timed out"))
    provider = MetaMessaging(
        access_token="fictional-meta-token", graph_version="v22.0", now=lambda: FROZEN_NOW
    )
    with pytest.raises(ProviderUnavailable):
        provider.send_text(
            account_id="999888777",
            recipient_id="351910000001",
            body="Olá",
            request_key=uuid.uuid4(),
            last_inbound_at=FROZEN_NOW,
        )
    assert recorded["host"] == "graph.facebook.com"
    assert recorded["timeout"] == 10
    assert recorded["closed"] is True


def test_transport_keeps_the_status_of_a_refusal_whose_reasons_do_not_arrive(monkeypatch):
    """Also for the ads client, which reads them: too many requests means that nothing was done."""
    from apps.integrations.meta_client import _exchange

    for status in (400, 401, 403, 429):
        _stub_https_connection(monkeypatch, status=status, read_error=TimeoutError("stalled body"))
        request = ("graph.facebook.com", "POST", "/v27.0/1", {}, b"{}")
        assert _exchange(*request, keep_refusals=True) == (status, None)


def test_transport_preserves_definitive_4xx_status_even_if_body_read_stalls(monkeypatch):
    from apps.integrations.meta_client import MetaMessaging

    provider = MetaMessaging(
        access_token="fictional-meta-token", graph_version="v22.0", now=lambda: FROZEN_NOW
    )

    rec_403 = _stub_https_connection(
        monkeypatch, status=403, read_error=TimeoutError("stalled body")
    )
    with pytest.raises(ProviderRejected) as exc_403:
        provider.send_text(
            account_id="999888777",
            recipient_id="351910000001",
            body="Olá",
            request_key=uuid.uuid4(),
            last_inbound_at=FROZEN_NOW,
        )
    assert exc_403.value.code == "meta_authorization_required"
    assert rec_403["read_called"] is False
    assert rec_403["closed"] is True

    rec_400 = _stub_https_connection(
        monkeypatch, status=400, read_error=TimeoutError("stalled body")
    )
    with pytest.raises(ProviderRejected) as exc_400:
        provider.send_text(
            account_id="999888777",
            recipient_id="351910000001",
            body="Olá",
            request_key=uuid.uuid4(),
            last_inbound_at=FROZEN_NOW,
        )
    assert exc_400.value.code == "provider_rejected"
    assert rec_400["closed"] is True

    _stub_https_connection(monkeypatch, status=502, body=b"<html>Bad Gateway</html>")
    with pytest.raises(ProviderUnavailable):
        provider.send_text(
            account_id="999888777",
            recipient_id="351910000001",
            body="Olá",
            request_key=uuid.uuid4(),
            last_inbound_at=FROZEN_NOW,
        )

    _stub_https_connection(monkeypatch, status=200, body=b"<html>Unexpected</html>")
    with pytest.raises(ProviderUnavailable):
        provider.send_text(
            account_id="999888777",
            recipient_id="351910000001",
            body="Olá",
            request_key=uuid.uuid4(),
            last_inbound_at=FROZEN_NOW,
        )


@pytest.mark.django_db
def test_live_send_retry_across_restart_and_window_expiry_never_reposts(monkeypatch, time_machine):
    from apps.integrations import meta_client

    time_machine.move_to(FROZEN_NOW, tick=False)
    actor = User.objects.create_user(username="staff-meta-1", password="fictional-password-1")
    account = ChannelAccount.objects.create(
        provider=Provider.WHATSAPP, external_account_id="999888777", label="Sandbox"
    )
    identity = ChannelIdentity.objects.create(
        channel_account=account, external_identity_id="351910000001"
    )
    conversation = Conversation.objects.create(
        channel_identity=identity, last_inbound_at=FROZEN_NOW - timedelta(hours=23)
    )
    Conversation.objects.filter(id=conversation.id).update(assigned_to=actor)

    posts = []

    def failing_exchange(host, method, path, headers, body):
        posts.append(path)
        raise ProviderUnavailable()

    monkeypatch.setattr(meta_client, "_exchange", failing_exchange)
    # Return a fresh MetaMessaging instance on every call to simulate a process restart.
    monkeypatch.setattr(
        providers,
        "messaging",
        lambda provider=None: meta_client.MetaMessaging(
            access_token="fictional-meta-token", graph_version="v22.0", now=lambda: FROZEN_NOW
        ),
    )

    key = uuid.uuid4()
    first = send_message(conversation=conversation, body="Olá", client_request_key=key, actor=actor)
    assert (first.state, first.error_code) == ("UNKNOWN", "provider_unavailable")
    assert len(posts) == 1

    # Retry while still inside the 24h window with a fresh client instance: zero extra POSTs.
    in_window_retry = send_message(
        conversation=conversation, body="Olá", client_request_key=key, actor=actor
    )
    assert (in_window_retry.id, in_window_retry.state, in_window_retry.error_code) == (
        first.id,
        "UNKNOWN",
        "provider_unavailable",
    )
    assert len(posts) == 1

    # Advance past the 24h window and retry with a brand-new MetaMessaging instance.
    after_window = FROZEN_NOW + timedelta(hours=2)
    time_machine.move_to(after_window, tick=False)
    monkeypatch.setattr(
        providers,
        "messaging",
        lambda provider=None: meta_client.MetaMessaging(
            access_token="fictional-meta-token", graph_version="v22.0", now=lambda: after_window
        ),
    )
    retried = send_message(
        conversation=conversation, body="Olá", client_request_key=key, actor=actor
    )
    assert (retried.id, retried.state, retried.error_code) == (
        first.id,
        "UNKNOWN",
        "provider_unavailable",
    )
    assert len(posts) == 1

    # A later WhatsApp status webhook carrying biz_opaque_callback_data reconciles the row.
    delivery = WebhookDelivery.objects.create(
        provider=WebhookDelivery.Source.META_WHATSAPP,
        dedupe_key="reconcile-status-1",
        payload={
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "changes": [
                        {
                            "field": "messages",
                            "value": {
                                "metadata": {"phone_number_id": "999888777"},
                                "statuses": [
                                    {
                                        "id": "wamid.reconciled1",
                                        "status": "delivered",
                                        "timestamp": "1790247600",
                                        "biz_opaque_callback_data": str(key),
                                    }
                                ],
                            },
                        }
                    ]
                }
            ],
        },
    )
    process_webhook(delivery=delivery)
    reconciled = Message.objects.get(id=first.id)
    conversation.refresh_from_db()
    assert reconciled.state == "DELIVERED"
    assert reconciled.provider_message_id == "wamid.reconciled1"
    assert reconciled.error_code is None
    assert conversation.waiting_on == "CONTACT"
    assert len(posts) == 1


@pytest.mark.django_db(transaction=True)
def test_concurrent_live_send_with_same_key_issues_at_most_one_post(monkeypatch, time_machine):
    from apps.integrations import meta_client

    time_machine.move_to(FROZEN_NOW, tick=False)
    actor = User.objects.create_user(username="staff-meta-2", password="fictional-password-1")
    account = ChannelAccount.objects.create(
        provider=Provider.WHATSAPP, external_account_id="999888778", label="Sandbox 2"
    )
    identity = ChannelIdentity.objects.create(
        channel_account=account, external_identity_id="351910000002"
    )
    conversation = Conversation.objects.create(
        channel_identity=identity, last_inbound_at=FROZEN_NOW - timedelta(minutes=5)
    )
    Conversation.objects.filter(id=conversation.id).update(assigned_to=actor)

    entered = threading.Event()
    release = threading.Event()
    posts = []

    def slow_exchange(host, method, path, headers, body):
        posts.append(path)
        entered.set()
        release.wait(timeout=3)
        return 200, json.dumps({"messages": [{"id": "wamid.race1"}]}).encode()

    monkeypatch.setattr(meta_client, "_exchange", slow_exchange)
    monkeypatch.setattr(
        providers,
        "messaging",
        lambda provider=None: meta_client.MetaMessaging(
            access_token="fictional-meta-token", graph_version="v22.0", now=lambda: FROZEN_NOW
        ),
    )

    key = uuid.uuid4()
    results = []

    def worker():
        try:
            results.append(
                send_message(
                    conversation=conversation, body="Olá", client_request_key=key, actor=actor
                )
            )
        finally:
            close_old_connections()

    first_thread = threading.Thread(target=worker)
    first_thread.start()
    assert entered.wait(timeout=3)
    second_thread = threading.Thread(target=worker)
    second_thread.start()
    second_thread.join(timeout=3)
    release.set()
    first_thread.join(timeout=3)

    assert len(posts) == 1
    assert any(msg.state == "SENT" and msg.provider_message_id == "wamid.race1" for msg in results)


def test_providers_messaging_returns_live_client_when_integrations_live():
    from apps.integrations.meta_client import MetaMessaging

    providers.reset()
    try:
        with override_settings(
            INTEGRATIONS="live",
            META_ACCESS_TOKEN="fictional-token",
            META_GRAPH_VERSION="v22.0",
        ):
            client_instance = providers.messaging()
            assert isinstance(client_instance, MetaMessaging)
            assert client_instance.graph_version == "v22.0"
    finally:
        providers.reset()


@pytest.mark.django_db
def test_unmatched_status_preceding_correlated_callback_reconciles_message(
    monkeypatch, time_machine
):
    from apps.integrations import meta_client

    time_machine.move_to(FROZEN_NOW, tick=False)
    actor = User.objects.create_user(username="staff-meta-3", password="fictional-password-1")
    account = ChannelAccount.objects.create(
        provider=Provider.WHATSAPP, external_account_id="999888779", label="Sandbox 3"
    )
    identity = ChannelIdentity.objects.create(
        channel_account=account, external_identity_id="351910000003"
    )
    conversation = Conversation.objects.create(
        channel_identity=identity, last_inbound_at=FROZEN_NOW - timedelta(minutes=5)
    )
    Conversation.objects.filter(id=conversation.id).update(assigned_to=actor)

    posts = []

    def failing_exchange(host, method, path, headers, body):
        posts.append(path)
        raise ProviderUnavailable()

    monkeypatch.setattr(meta_client, "_exchange", failing_exchange)
    monkeypatch.setattr(
        providers,
        "messaging",
        lambda provider=None: meta_client.MetaMessaging(
            access_token="fictional-meta-token", graph_version="v22.0", now=lambda: FROZEN_NOW
        ),
    )

    key = uuid.uuid4()
    pending = send_message(
        conversation=conversation, body="Olá", client_request_key=key, actor=actor
    )
    assert pending.state == "UNKNOWN"

    # First webhook: DELIVERED without biz_opaque_callback_data -> stored unmatched.
    uncorrelated = WebhookDelivery.objects.create(
        provider=WebhookDelivery.Source.META_WHATSAPP,
        dedupe_key="unmatched-first-1",
        payload={
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "changes": [
                        {
                            "field": "messages",
                            "value": {
                                "metadata": {"phone_number_id": "999888779"},
                                "statuses": [
                                    {
                                        "id": "wamid.early1",
                                        "status": "delivered",
                                        "timestamp": "1790247600",
                                    }
                                ],
                            },
                        }
                    ]
                }
            ],
        },
    )
    process_webhook(delivery=uncorrelated)
    assert MessageEvent.objects.get(provider_message_id="wamid.early1").message_id is None

    # Second webhook: same provider ID and status, now carrying biz_opaque_callback_data.
    correlated = WebhookDelivery.objects.create(
        provider=WebhookDelivery.Source.META_WHATSAPP,
        dedupe_key="correlated-second-1",
        payload={
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "changes": [
                        {
                            "field": "messages",
                            "value": {
                                "metadata": {"phone_number_id": "999888779"},
                                "statuses": [
                                    {
                                        "id": "wamid.early1",
                                        "status": "delivered",
                                        "timestamp": "1790247601",
                                        "biz_opaque_callback_data": str(key),
                                    }
                                ],
                            },
                        }
                    ]
                }
            ],
        },
    )
    process_webhook(delivery=correlated)
    pending.refresh_from_db()
    conversation.refresh_from_db()
    assert pending.state == "DELIVERED"
    assert pending.provider_message_id == "wamid.early1"
    assert pending.error_code is None
    assert MessageEvent.objects.get(provider_message_id="wamid.early1").message_id == pending.id
    assert conversation.waiting_on == "CONTACT"
    assert len(posts) == 1


@pytest.mark.django_db
def test_pre_dispatch_dns_failure_allows_one_recovery_send_after_dns_recovers(
    monkeypatch, time_machine
):
    from apps.integrations import meta_client

    time_machine.move_to(FROZEN_NOW, tick=False)
    actor = User.objects.create_user(username="staff-meta-4", password="fictional-password-1")
    account = ChannelAccount.objects.create(
        provider=Provider.WHATSAPP, external_account_id="999888780", label="Sandbox 4"
    )
    identity = ChannelIdentity.objects.create(
        channel_account=account, external_identity_id="351910000004"
    )
    conversation = Conversation.objects.create(
        channel_identity=identity, last_inbound_at=FROZEN_NOW - timedelta(minutes=5)
    )
    Conversation.objects.filter(id=conversation.id).update(assigned_to=actor)

    monkeypatch.setattr(
        providers,
        "messaging",
        lambda provider=None: meta_client.MetaMessaging(
            access_token="fictional-meta-token", graph_version="v22.0", now=lambda: FROZEN_NOW
        ),
    )

    rec_fail = _stub_https_connection(monkeypatch, connect_error=socket.gaierror("dns failed"))
    key = uuid.uuid4()
    first = send_message(conversation=conversation, body="Olá", client_request_key=key, actor=actor)
    assert (first.state, first.error_code) == ("PENDING", "provider_unreachable")
    assert rec_fail["request_called"] is False

    # DNS recovers inside the window: same key reclaims and sends once.
    rec_ok = _stub_https_connection(
        monkeypatch,
        status=200,
        body=json.dumps({"messages": [{"id": "wamid.recovered1"}]}).encode(),
    )
    recovered = send_message(
        conversation=conversation, body="Olá", client_request_key=key, actor=actor
    )
    assert (recovered.id, recovered.state, recovered.provider_message_id, recovered.error_code) == (
        first.id,
        "SENT",
        "wamid.recovered1",
        None,
    )
    assert rec_ok["request_called"] is True


def test_malformed_biz_opaque_callback_data_is_ignored_safely(monkeypatch):
    provider, _ = client(monkeypatch, [])
    events = provider.parse_webhook(
        {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "changes": [
                        {
                            "field": "messages",
                            "value": {
                                "metadata": {"phone_number_id": "999888777"},
                                "statuses": [
                                    {
                                        "id": "wamid.badkey",
                                        "status": "failed",
                                        "timestamp": "1790247600",
                                        "errors": [{"code": 131047}],
                                        "biz_opaque_callback_data": "not-a-uuid",
                                    }
                                ],
                            },
                        }
                    ]
                }
            ],
        }
    )
    assert len(events) == 1
    assert isinstance(events[0], StatusUpdate)
    assert events[0].request_key is None
    assert events[0].error_code == "131047"


@pytest.mark.django_db
@pytest.mark.parametrize(
    "connect_error",
    [socket.gaierror("dns failed"), TimeoutError("tcp connect timed out")],
)
def test_pre_dispatch_connect_error_allows_recovery_or_blocks_after_window(
    monkeypatch, time_machine, connect_error
):
    from apps.core.errors import DomainError
    from apps.integrations import meta_client

    time_machine.move_to(FROZEN_NOW, tick=False)
    actor = User.objects.create_user(username="staff-meta-5", password="fictional-password-1")
    account = ChannelAccount.objects.create(
        provider=Provider.WHATSAPP, external_account_id="999888781", label="Sandbox 5"
    )
    identity = ChannelIdentity.objects.create(
        channel_account=account, external_identity_id="351910000005"
    )
    conversation = Conversation.objects.create(
        channel_identity=identity, last_inbound_at=FROZEN_NOW - timedelta(hours=23)
    )
    Conversation.objects.filter(id=conversation.id).update(assigned_to=actor)
    monkeypatch.setattr(
        providers,
        "messaging",
        lambda provider=None: meta_client.MetaMessaging(
            access_token="fictional-meta-token", graph_version="v22.0", now=lambda: FROZEN_NOW
        ),
    )

    rec_fail = _stub_https_connection(monkeypatch, connect_error=connect_error)
    key = uuid.uuid4()
    pending = send_message(
        conversation=conversation, body="Olá", client_request_key=key, actor=actor
    )
    assert (pending.state, pending.error_code) == ("PENDING", "provider_unreachable")
    assert rec_fail["request_called"] is False

    # Connectivity returns inside the window: same key reclaims and sends once.
    rec_ok = _stub_https_connection(
        monkeypatch,
        status=200,
        body=json.dumps(
            {"messages": [{"id": f"wamid.rec.{type(connect_error).__name__}"}]}
        ).encode(),
    )
    recovered = send_message(
        conversation=conversation, body="Olá", client_request_key=key, actor=actor
    )
    assert (recovered.id, recovered.state, recovered.error_code) == (pending.id, "SENT", None)
    assert rec_ok["request_called"] is True

    # If the 24h window closes before connectivity returns, retry is refused with 0 POSTs.
    rec_fail_2 = _stub_https_connection(monkeypatch, connect_error=connect_error)
    key_2 = uuid.uuid4()
    pending_2 = send_message(
        conversation=conversation, body="Segunda", client_request_key=key_2, actor=actor
    )
    assert (pending_2.state, pending_2.error_code) == ("PENDING", "provider_unreachable")
    assert rec_fail_2["request_called"] is False

    time_machine.move_to(FROZEN_NOW + timedelta(hours=2), tick=False)
    rec_after = _stub_https_connection(monkeypatch, status=200, body=b'{"messages":[{"id":"x"}]}')
    with pytest.raises(DomainError):
        send_message(
            conversation=conversation, body="Segunda", client_request_key=key_2, actor=actor
        )
    assert rec_after == {}


@pytest.mark.django_db
def test_correlated_failed_mid_dispatch_and_cross_account_status_callbacks(
    monkeypatch, time_machine
):
    from apps.integrations import meta_client

    time_machine.move_to(FROZEN_NOW, tick=False)
    actor = User.objects.create_user(username="staff-meta-6", password="fictional-password-1")
    account_a = ChannelAccount.objects.create(
        provider=Provider.WHATSAPP, external_account_id="999888782", label="Sandbox A"
    )
    account_b = ChannelAccount.objects.create(
        provider=Provider.WHATSAPP, external_account_id="999888783", label="Sandbox B"
    )
    identity = ChannelIdentity.objects.create(
        channel_account=account_a, external_identity_id="351910000006"
    )
    conversation = Conversation.objects.create(
        channel_identity=identity,
        waiting_on=Conversation.WaitingOn.CLINIC,
        last_inbound_at=FROZEN_NOW - timedelta(minutes=5),
    )
    Conversation.objects.filter(id=conversation.id).update(assigned_to=actor)

    monkeypatch.setattr(
        providers,
        "messaging",
        lambda provider=None: meta_client.MetaMessaging(
            access_token="fictional-meta-token", graph_version="v22.0", now=lambda: FROZEN_NOW
        ),
    )
    _stub_https_connection(monkeypatch, error=TimeoutError("lost response"))

    # 1. Failed correlated callback preserves provider error_code and waiting_on=CLINIC.
    failed_key = uuid.uuid4()
    failed_msg = send_message(
        conversation=conversation, body="Falha", client_request_key=failed_key, actor=actor
    )
    assert failed_msg.state == "UNKNOWN"

    # Cross-account callback with the same key must NOT bind account_a's message.
    cross = WebhookDelivery.objects.create(
        provider=WebhookDelivery.Source.META_WHATSAPP,
        dedupe_key="cross-account-1",
        payload={
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "changes": [
                        {
                            "field": "messages",
                            "value": {
                                "metadata": {"phone_number_id": account_b.external_account_id},
                                "statuses": [
                                    {
                                        "id": "wamid.cross1",
                                        "status": "delivered",
                                        "timestamp": "1790247600",
                                        "biz_opaque_callback_data": str(failed_key),
                                    }
                                ],
                            },
                        }
                    ]
                }
            ],
        },
    )
    process_webhook(delivery=cross)
    failed_msg.refresh_from_db()
    assert failed_msg.state == "UNKNOWN"
    assert failed_msg.provider_message_id is None
    assert (
        MessageEvent.objects.get(
            channel_account=account_b, provider_message_id="wamid.cross1"
        ).message_id
        is None
    )

    # Now the real account sends a FAILED status callback.
    failed_delivery = WebhookDelivery.objects.create(
        provider=WebhookDelivery.Source.META_WHATSAPP,
        dedupe_key="failed-correlated-1",
        payload={
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "changes": [
                        {
                            "field": "messages",
                            "value": {
                                "metadata": {"phone_number_id": account_a.external_account_id},
                                "statuses": [
                                    {
                                        "id": "wamid.failed1",
                                        "status": "failed",
                                        "timestamp": "1790247601",
                                        "errors": [{"code": 131047}],
                                        "biz_opaque_callback_data": str(failed_key),
                                    }
                                ],
                            },
                        }
                    ]
                }
            ],
        },
    )
    process_webhook(delivery=failed_delivery)
    failed_msg.refresh_from_db()
    conversation.refresh_from_db()
    assert (failed_msg.state, failed_msg.error_code, failed_msg.provider_message_id) == (
        "FAILED",
        "131047",
        "wamid.failed1",
    )
    assert conversation.waiting_on == Conversation.WaitingOn.CLINIC

    # 2. A message stuck mid-dispatch (error_code="dispatching") reconciles cleanly on SENT.
    mid_key = uuid.uuid4()
    mid_msg = Message.objects.create(
        conversation=conversation,
        channel_account=account_a,
        direction=Message.Direction.OUTBOUND,
        body="A enviar",
        state=Message.State.PENDING,
        error_code="dispatching",
        client_request_key=mid_key,
        sent_by=actor,
    )
    sent_delivery = WebhookDelivery.objects.create(
        provider=WebhookDelivery.Source.META_WHATSAPP,
        dedupe_key="mid-dispatch-1",
        payload={
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "changes": [
                        {
                            "field": "messages",
                            "value": {
                                "metadata": {"phone_number_id": account_a.external_account_id},
                                "statuses": [
                                    {
                                        "id": "wamid.mid1",
                                        "status": "sent",
                                        "timestamp": "1790247602",
                                        "biz_opaque_callback_data": str(mid_key),
                                    }
                                ],
                            },
                        }
                    ]
                }
            ],
        },
    )
    process_webhook(delivery=sent_delivery)
    mid_msg.refresh_from_db()
    conversation.refresh_from_db()
    assert (mid_msg.state, mid_msg.error_code, mid_msg.provider_message_id) == (
        "SENT",
        None,
        "wamid.mid1",
    )
    assert conversation.waiting_on == Conversation.WaitingOn.CONTACT


@pytest.mark.django_db(transaction=True)
def test_concurrent_uncorrelated_delivered_and_correlated_sent_reconcile(monkeypatch, time_machine):
    time_machine.move_to(FROZEN_NOW, tick=False)
    actor = User.objects.create_user(username="staff-meta-7", password="fictional-password-1")
    account = ChannelAccount.objects.create(
        provider=Provider.WHATSAPP, external_account_id="999888784", label="Sandbox 7"
    )
    identity = ChannelIdentity.objects.create(
        channel_account=account, external_identity_id="351910000007"
    )
    conversation = Conversation.objects.create(
        channel_identity=identity, last_inbound_at=FROZEN_NOW - timedelta(minutes=5)
    )
    Conversation.objects.filter(id=conversation.id).update(assigned_to=actor)
    key = uuid.uuid4()
    msg = Message.objects.create(
        conversation=conversation,
        channel_account=account,
        direction=Message.Direction.OUTBOUND,
        body="Concorrente",
        state=Message.State.PENDING,
        error_code="provider_unavailable",
        client_request_key=key,
        sent_by=actor,
    )

    d_sent = WebhookDelivery.objects.create(
        provider=WebhookDelivery.Source.META_WHATSAPP,
        dedupe_key="race-sent-1",
        payload={
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "changes": [
                        {
                            "field": "messages",
                            "value": {
                                "metadata": {"phone_number_id": account.external_account_id},
                                "statuses": [
                                    {
                                        "id": "wamid.concurrent1",
                                        "status": "sent",
                                        "timestamp": "1790247600",
                                        "biz_opaque_callback_data": str(key),
                                    }
                                ],
                            },
                        }
                    ]
                }
            ],
        },
    )
    d_delivered = WebhookDelivery.objects.create(
        provider=WebhookDelivery.Source.META_WHATSAPP,
        dedupe_key="race-delivered-1",
        payload={
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "changes": [
                        {
                            "field": "messages",
                            "value": {
                                "metadata": {"phone_number_id": account.external_account_id},
                                "statuses": [
                                    {
                                        "id": "wamid.concurrent1",
                                        "status": "delivered",
                                        "timestamp": "1790247601",
                                    }
                                ],
                            },
                        }
                    ]
                }
            ],
        },
    )

    def run_delivery(delivery):
        try:
            process_webhook(delivery=delivery)
        finally:
            close_old_connections()

    t1 = threading.Thread(target=run_delivery, args=(d_sent,))
    t2 = threading.Thread(target=run_delivery, args=(d_delivered,))
    t1.start()
    t2.start()
    t1.join(timeout=5)
    t2.join(timeout=5)

    msg.refresh_from_db()
    assert msg.state == "DELIVERED"
    assert msg.provider_message_id == "wamid.concurrent1"
    assert msg.error_code is None
    assert (
        MessageEvent.objects.filter(provider_message_id="wamid.concurrent1", message=msg).count()
        == 2
    )


@pytest.mark.django_db
def test_recovered_pre_dispatch_send_updates_sent_at_after_intervening_inbound(
    monkeypatch, time_machine
):
    from apps.integrations import meta_client

    time_machine.move_to(FROZEN_NOW, tick=False)
    actor = User.objects.create_user(username="staff-meta-8", password="fictional-password-1")
    account = ChannelAccount.objects.create(
        provider=Provider.WHATSAPP, external_account_id="999888785", label="Sandbox 8"
    )
    identity = ChannelIdentity.objects.create(
        channel_account=account, external_identity_id="351910000008"
    )
    conversation = Conversation.objects.create(
        channel_identity=identity,
        waiting_on=Conversation.WaitingOn.CLINIC,
        last_inbound_at=FROZEN_NOW - timedelta(minutes=5),
    )
    Conversation.objects.filter(id=conversation.id).update(assigned_to=actor)

    monkeypatch.setattr(
        providers,
        "messaging",
        lambda provider=None: meta_client.MetaMessaging(
            access_token="fictional-meta-token", graph_version="v22.0", now=lambda: FROZEN_NOW
        ),
    )
    _stub_https_connection(monkeypatch, connect_error=TimeoutError("connect timed out"))
    key = uuid.uuid4()
    pending = send_message(
        conversation=conversation, body="Olá", client_request_key=key, actor=actor
    )
    assert pending.error_code == "provider_unreachable"

    # Contact replies at 10:05; staff retries at 10:10 -> conversation must wait on CONTACT.
    conversation.last_inbound_at = FROZEN_NOW + timedelta(minutes=5)
    conversation.save(update_fields=["last_inbound_at"])
    retry_time = FROZEN_NOW + timedelta(minutes=10)
    time_machine.move_to(retry_time, tick=False)
    monkeypatch.setattr(
        providers,
        "messaging",
        lambda provider=None: meta_client.MetaMessaging(
            access_token="fictional-meta-token", graph_version="v22.0", now=lambda: retry_time
        ),
    )
    _stub_https_connection(
        monkeypatch,
        status=200,
        body=json.dumps({"messages": [{"id": "wamid.recovered_after_inbound"}]}).encode(),
    )
    recovered = send_message(
        conversation=conversation, body="Olá", client_request_key=key, actor=actor
    )
    conversation.refresh_from_db()
    assert recovered.state == "SENT"
    assert recovered.sent_at == retry_time
    assert conversation.waiting_on == Conversation.WaitingOn.CONTACT


@pytest.mark.django_db(transaction=True)
def test_opposite_order_multi_account_batches_and_http_response_binding_do_not_race(
    monkeypatch, time_machine
):
    time_machine.move_to(FROZEN_NOW, tick=False)
    account_a = ChannelAccount.objects.create(
        provider=Provider.WHATSAPP, external_account_id="999888786", label="Batch A"
    )
    account_b = ChannelAccount.objects.create(
        provider=Provider.WHATSAPP, external_account_id="999888787", label="Batch B"
    )

    def batch_payload(first_acc, second_acc, suffix):
        return {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "changes": [
                        {
                            "field": "messages",
                            "value": {
                                "metadata": {"phone_number_id": first_acc.external_account_id},
                                "statuses": [
                                    {
                                        "id": f"wamid.b1.{suffix}",
                                        "status": "delivered",
                                        "timestamp": "1790247600",
                                    }
                                ],
                            },
                        },
                        {
                            "field": "messages",
                            "value": {
                                "metadata": {"phone_number_id": second_acc.external_account_id},
                                "statuses": [
                                    {
                                        "id": f"wamid.b2.{suffix}",
                                        "status": "delivered",
                                        "timestamp": "1790247601",
                                    }
                                ],
                            },
                        },
                    ]
                }
            ],
        }

    d1 = WebhookDelivery.objects.create(
        provider=WebhookDelivery.Source.META_WHATSAPP,
        dedupe_key="multi-order-1",
        payload=batch_payload(account_a, account_b, "1"),
    )
    d2 = WebhookDelivery.objects.create(
        provider=WebhookDelivery.Source.META_WHATSAPP,
        dedupe_key="multi-order-2",
        payload=batch_payload(account_b, account_a, "2"),
    )
    errors = []

    def run(delivery):
        try:
            process_webhook(delivery=delivery)
        except Exception as exc:
            errors.append(exc)
        finally:
            close_old_connections()

    t1 = threading.Thread(target=run, args=(d1,))
    t2 = threading.Thread(target=run, args=(d2,))
    t1.start()
    t2.start()
    t1.join(timeout=5)
    t2.join(timeout=5)

    assert errors == []
    d1.refresh_from_db()
    d2.refresh_from_db()
    assert (d1.state, d2.state) == ("PROCESSED", "PROCESSED")


def test_deeply_nested_json_responses_map_to_provider_errors(monkeypatch):
    deep = b"[" * 2000 + b"]" * 2000
    provider, _ = client(monkeypatch, [(200, deep), (400, deep)])
    with pytest.raises(ProviderUnavailable):
        provider.send_text(
            account_id="999888777",
            recipient_id="351910000001",
            body="Olá",
            request_key=uuid.uuid4(),
            last_inbound_at=FROZEN_NOW,
        )
    with pytest.raises(ProviderRejected):
        provider.send_text(
            account_id="999888777",
            recipient_id="351910000001",
            body="Olá",
            request_key=uuid.uuid4(),
            last_inbound_at=FROZEN_NOW,
        )


@pytest.mark.django_db(transaction=True)
def test_failed_callback_before_http_success_keeps_waiting_on_clinic_and_serializes_binding(
    monkeypatch, time_machine
):
    from apps.integrations import meta_client

    time_machine.move_to(FROZEN_NOW, tick=False)
    actor = User.objects.create_user(username="staff-meta-9", password="fictional-password-1")
    account = ChannelAccount.objects.create(
        provider=Provider.WHATSAPP, external_account_id="999888788", label="Sandbox 9"
    )
    identity = ChannelIdentity.objects.create(
        channel_account=account, external_identity_id="351910000009"
    )
    conversation = Conversation.objects.create(
        channel_identity=identity,
        waiting_on=Conversation.WaitingOn.CLINIC,
        last_inbound_at=FROZEN_NOW - timedelta(minutes=5),
    )
    Conversation.objects.filter(id=conversation.id).update(assigned_to=actor)

    key = uuid.uuid4()

    def exchange_with_early_failed_callback(host, method, path, headers, body):
        # Correlated FAILED callback commits before the HTTP 200 response returns.
        delivery = WebhookDelivery.objects.create(
            provider=WebhookDelivery.Source.META_WHATSAPP,
            dedupe_key="early-failed-before-200",
            payload={
                "object": "whatsapp_business_account",
                "entry": [
                    {
                        "changes": [
                            {
                                "field": "messages",
                                "value": {
                                    "metadata": {"phone_number_id": account.external_account_id},
                                    "statuses": [
                                        {
                                            "id": "wamid.failed_early",
                                            "status": "failed",
                                            "timestamp": "1790247600",
                                            "errors": [{"code": 131047}],
                                            "biz_opaque_callback_data": str(key),
                                        }
                                    ],
                                },
                            }
                        ]
                    }
                ],
            },
        )
        process_webhook(delivery=delivery)
        return 200, json.dumps({"messages": [{"id": "wamid.failed_early"}]}).encode()

    monkeypatch.setattr(meta_client, "_exchange", exchange_with_early_failed_callback)
    monkeypatch.setattr(
        providers,
        "messaging",
        lambda provider=None: meta_client.MetaMessaging(
            access_token="fictional-meta-token", graph_version="v22.0", now=lambda: FROZEN_NOW
        ),
    )
    result = send_message(
        conversation=conversation, body="Olá", client_request_key=key, actor=actor
    )
    conversation.refresh_from_db()
    assert result.state == "FAILED"
    assert conversation.waiting_on == Conversation.WaitingOn.CLINIC

    # Overlap an uncorrelated DELIVERED webhook with a successful HTTP 200 send response.
    key_2 = uuid.uuid4()
    delivery_2 = WebhookDelivery.objects.create(
        provider=WebhookDelivery.Source.META_WHATSAPP,
        dedupe_key="overlap-http-and-delivered",
        payload={
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "changes": [
                        {
                            "field": "messages",
                            "value": {
                                "metadata": {"phone_number_id": account.external_account_id},
                                "statuses": [
                                    {
                                        "id": "wamid.overlap_ok",
                                        "status": "delivered",
                                        "timestamp": "1790247601",
                                    }
                                ],
                            },
                        }
                    ]
                }
            ],
        },
    )
    webhook_started = threading.Event()

    def exchange_triggering_concurrent_delivered(host, method, path, headers, body):
        def run_webhook():
            try:
                webhook_started.set()
                process_webhook(delivery=delivery_2)
            finally:
                close_old_connections()

        t = threading.Thread(target=run_webhook)
        t.start()
        webhook_started.wait(timeout=2)
        t.join(timeout=3)
        return 200, json.dumps({"messages": [{"id": "wamid.overlap_ok"}]}).encode()

    monkeypatch.setattr(meta_client, "_exchange", exchange_triggering_concurrent_delivered)
    result_2 = send_message(
        conversation=conversation, body="Overlap", client_request_key=key_2, actor=actor
    )
    assert result_2.state == "DELIVERED"
    assert (
        MessageEvent.objects.get(provider_message_id="wamid.overlap_ok").message_id == result_2.id
    )


def test_graph_400_oauth_exception_non_190_is_provider_rejected(monkeypatch):
    provider, _ = client(
        monkeypatch,
        [
            (
                400,
                json.dumps(
                    {
                        "error": {
                            "code": 131047,
                            "type": "OAuthException",
                            "message": "Re-engagement message",
                        }
                    }
                ).encode(),
            )
        ],
    )
    with pytest.raises(ProviderRejected) as exc:
        provider.send_text(
            account_id="999888777",
            recipient_id="351910000001",
            body="Bom dia",
            request_key=uuid.uuid4(),
            last_inbound_at=FROZEN_NOW,
        )
    assert exc.value.code == "provider_rejected"


@pytest.mark.django_db
def test_rate_limit_429_allows_same_key_retry(monkeypatch, settings):
    settings.INTEGRATIONS = "live"
    settings.META_ACCESS_TOKEN = "live-token"
    providers.reset()
    try:
        account = ChannelAccount.objects.create(
            provider=Provider.WHATSAPP,
            external_account_id="999888799",
            label="WhatsApp 429",
        )
        identity = ChannelIdentity.objects.create(
            channel_account=account, external_identity_id="351910000099"
        )
        conversation = Conversation.objects.create(
            channel_identity=identity, last_inbound_at=timezone.now()
        )
        actor = User.objects.create_user(username="staff-429", password="x")
        Conversation.objects.filter(id=conversation.id).update(assigned_to=actor)
        key = uuid.uuid4()
        responses = [
            (429, b'{"error": {"message": "rate limited"}}'),
            (200, json.dumps({"messages": [{"id": "wamid.after_429"}]}).encode()),
        ]
        monkeypatch.setattr(meta_client, "_exchange", lambda *a, **kw: responses.pop(0))

        first = send_message(
            conversation=conversation, body="Ola", client_request_key=key, actor=actor
        )
        assert first.state == "PENDING"
        assert first.error_code == "provider_unreachable"

        retried = send_message(
            conversation=conversation, body="Ola", client_request_key=key, actor=actor
        )
        assert retried.id == first.id
        assert retried.state == "SENT"
        assert retried.provider_message_id == "wamid.after_429"
    finally:
        providers.reset()


@pytest.mark.django_db
def test_first_live_claim_updates_sent_at(monkeypatch, settings):
    settings.INTEGRATIONS = "live"
    settings.META_ACCESS_TOKEN = "live-token"
    providers.reset()
    try:
        account = ChannelAccount.objects.create(
            provider=Provider.WHATSAPP,
            external_account_id="999888798",
            label="WhatsApp Claim",
        )
        identity = ChannelIdentity.objects.create(
            channel_account=account, external_identity_id="351910000098"
        )
        earlier = timezone.now() - timedelta(minutes=5)
        conversation = Conversation.objects.create(
            channel_identity=identity, last_inbound_at=earlier, last_message_at=earlier
        )
        actor = User.objects.create_user(username="staff-long", password="x")
        Conversation.objects.filter(id=conversation.id).update(assigned_to=actor)
        key = uuid.uuid4()
        pending = Message.objects.create(
            conversation=conversation,
            channel_account=account,
            direction=Message.Direction.OUTBOUND,
            body="Resposta",
            state=Message.State.PENDING,
            client_request_key=key,
            sent_by=actor,
            sent_at=earlier,
        )
        mid_inbound = timezone.now() - timedelta(minutes=2)
        Conversation.objects.filter(id=conversation.id).update(
            last_inbound_at=mid_inbound, last_message_at=mid_inbound
        )
        conversation.refresh_from_db()

        monkeypatch.setattr(
            meta_client,
            "_exchange",
            lambda *a, **kw: (200, json.dumps({"messages": [{"id": "wamid.claim_ok"}]}).encode()),
        )
        sent = send_message(
            conversation=conversation, body="Resposta", client_request_key=key, actor=actor
        )
        assert sent.id == pending.id
        assert sent.state == "SENT"
        assert sent.sent_at > mid_inbound
        conversation.refresh_from_db()
        assert conversation.waiting_on == Conversation.WaitingOn.CONTACT
    finally:
        providers.reset()
