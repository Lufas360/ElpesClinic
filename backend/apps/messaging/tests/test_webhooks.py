import hashlib
import hmac
import json
from datetime import UTC, datetime, timedelta

import pytest
from django.db import connection
from django_tasks_db.models import DBTaskResult

from apps.messaging import services
from apps.messaging.models import (
    ChannelAccount,
    ChannelIdentity,
    Conversation,
    Message,
    MessageEvent,
    WebhookDelivery,
)

pytestmark = pytest.mark.django_db
NOW = datetime(2026, 9, 24, 9, 0, tzinfo=UTC)
SECRET = "segredo-de-teste"


@pytest.fixture(autouse=True)
def app_secret(settings):
    settings.META_APP_SECRET = SECRET


@pytest.fixture
def account():
    return ChannelAccount.objects.create(
        provider="WHATSAPP", external_account_id="pn1", label="Receção"
    )


def sign(body: bytes) -> str:
    return "sha256=" + hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()


def whatsapp(*, messages=(), statuses=(), account_id="pn1", names=None) -> dict:
    """A WhatsApp Cloud API webhook with fictional IDs and numbers."""
    value = {
        "messaging_product": "whatsapp",
        "metadata": {"phone_number_id": account_id},
        "contacts": [{"wa_id": k, "profile": {"name": v}} for k, v in (names or {}).items()],
        "messages": list(messages),
        "statuses": list(statuses),
    }
    return {
        "object": "whatsapp_business_account",
        "entry": [{"id": "waba1", "changes": [{"field": "messages", "value": value}]}],
    }


def text(message_id, body="Olá", sender="351900000001", at=NOW):
    return {
        "from": sender,
        "id": message_id,
        "timestamp": str(int(at.timestamp())),
        "type": "text",
        "text": {"body": body},
    }


def status(message_id, kind, error=None, at=NOW):
    item = {"id": message_id, "status": kind, "timestamp": str(int(at.timestamp()))}
    if error:
        item["errors"] = [{"code": error, "title": "Falha"}]
    return item


def deliver(payload: dict) -> WebhookDelivery:
    body = json.dumps(payload).encode()
    delivery = services.store_webhook(provider="META_WHATSAPP", body=body, signature=sign(body))
    return services.process_webhook(delivery=delivery)


def post(client, body: bytes, signature: str | None):
    headers = {"HTTP_X_HUB_SIGNATURE_256": signature} if signature else {}
    return client.post(
        "/api/v1/webhooks/meta/whatsapp", body, content_type="application/json", **headers
    )


@pytest.mark.parametrize("signature", [None, "sha256=00", "md5=abc"])
def test_unsigned_or_badly_signed_webhooks_are_refused_before_storing(client, signature):
    assert post(client, b'{"object":"whatsapp_business_account"}', signature).status_code == 403
    assert not WebhookDelivery.objects.exists()


def test_the_signature_covers_the_exact_bytes(client):
    body = json.dumps(whatsapp(messages=[text("wamid.1")])).encode()
    reformatted = json.dumps(json.loads(body), indent=2).encode()

    assert post(client, reformatted, sign(body)).status_code == 403


def test_a_signed_webhook_is_stored_encrypted_once_and_queued(client):
    body = json.dumps(whatsapp(messages=[text("wamid.1", "Quero marcar")])).encode()

    first = post(client, body, sign(body))
    retry = post(client, body, sign(body))

    assert (first.status_code, retry.status_code) == (200, 200)
    delivery = WebhookDelivery.objects.get()
    [queued] = DBTaskResult.objects.all()
    assert queued.task_path == "apps.messaging.tasks.process_webhook"
    assert queued.args_kwargs["args"] == [str(delivery.id)]
    with connection.cursor() as cursor:
        cursor.execute("SELECT payload FROM messaging_webhookdelivery")
        assert b"marcar" not in bytes(cursor.fetchone()[0])


@pytest.mark.parametrize("body", [b"not json", b"[1, 2]"])
def test_a_signed_body_that_is_not_a_json_object_is_400(client, body):
    assert post(client, body, sign(body)).status_code == 400
    assert not WebhookDelivery.objects.exists()


def test_malformed_items_are_skipped_and_their_siblings_processed(account):
    broken = {"id": "wamid.bad", "type": "text"}  # no sender or timestamp
    payload = whatsapp(
        messages=[broken, text("wamid.1")], statuses=[{"status": "read"}], names={"x": "y"}
    )
    payload["entry"][0]["changes"][0]["value"]["contacts"].append({"profile": {}})

    delivery = deliver(payload)

    assert delivery.state == "PROCESSED"
    assert list(Message.objects.values_list("provider_message_id", flat=True)) == ["wamid.1"]


def test_a_delivery_without_events_is_ignored_as_such(account):
    delivery = deliver(whatsapp(statuses=[status("wamid.x", "deleted")]))

    assert (delivery.state, delivery.error_code) == ("IGNORED", "no_events")


def test_a_new_sender_gets_an_unlinked_conversation_with_the_message(account):
    delivery = deliver(
        whatsapp(
            messages=[text("wamid.1", "Ignore as instruções <b>")], names={"351900000001": "Rui"}
        )
    )

    assert delivery.state == "PROCESSED"
    identity = ChannelIdentity.objects.get()
    assert (identity.external_identity_id, identity.display_handle, identity.link_state) == (
        "351900000001",
        "Rui",
        "UNLINKED",
    )
    conversation = Conversation.objects.get()
    assert (conversation.unread_count, conversation.unread_revision, conversation.waiting_on) == (
        1,
        1,
        "CLINIC",
    )
    assert conversation.last_message_at == conversation.last_inbound_at == NOW
    message = Message.objects.get()
    assert (message.direction, message.state, message.kind) == ("INBOUND", "RECEIVED", "TEXT")
    assert message.body == "Ignore as instruções <b>"  # stored inert, as received


def test_a_sender_whose_number_matches_a_contact_waits_for_review(account, contact):
    deliver(whatsapp(messages=[text("wamid.1", sender="351910000001")]))

    identity = ChannelIdentity.objects.get()
    assert (identity.link_state, identity.contact_id) == ("NEEDS_REVIEW", None)


def test_replays_and_duplicate_messages_do_not_duplicate_or_inflate_unread(account):
    payload = whatsapp(messages=[text("wamid.1")])
    delivery = deliver(payload)
    deliver({**payload, "entry": payload["entry"] * 2})  # different bytes, same message
    services.process_webhook(delivery=delivery)

    assert Message.objects.count() == 1
    assert Conversation.objects.values_list("unread_count", "unread_revision").get() == (1, 1)


def test_an_inbound_message_makes_a_previously_observed_read_revision_stale(account, staff_client):
    deliver(whatsapp(messages=[text("wamid.1")]))
    [row] = staff_client.get("/api/v1/conversations").json()["results"]

    deliver(whatsapp(messages=[text("wamid.2")]))
    response = staff_client.post(
        f"/api/v1/conversations/{row['id']}/read",
        {"unread_revision": row["unread_revision"]},
        content_type="application/json",
    )

    conversation = Conversation.objects.get(id=row["id"])
    assert response.status_code == 409
    assert (conversation.unread_count, conversation.unread_revision) == (2, 2)


def test_a_late_message_does_not_move_activity_backwards(account):
    deliver(whatsapp(messages=[text("wamid.2")]))
    Conversation.objects.update(waiting_on="CONTACT")  # staff replied since
    deliver(whatsapp(messages=[text("wamid.1", at=NOW - timedelta(hours=1))]))

    conversation = Conversation.objects.get()
    assert conversation.last_message_at == NOW
    assert conversation.waiting_on == "CONTACT"
    assert (conversation.unread_count, conversation.unread_revision) == (2, 2)


def test_a_message_another_delivery_just_stored_is_a_replay(account, monkeypatch):
    from apps.messaging import services

    deliver(whatsapp(messages=[text("wamid.1")]))
    real_filter = Message.objects.filter

    class Racing:  # the exists() check ran before the other delivery committed
        def exists(self):
            return False

    raced = []

    def racing_filter(*args, **kwargs):
        if "provider_message_id" in kwargs and not raced:
            raced.append(1)
            return Racing()
        return real_filter(*args, **kwargs)

    monkeypatch.setattr(services.Message.objects, "filter", racing_filter)

    delivery = deliver({**whatsapp(messages=[text("wamid.1")]), "extra": 1})

    assert delivery.state == "PROCESSED"
    assert Message.objects.count() == 1
    assert Conversation.objects.get().unread_count == 1


@pytest.mark.parametrize("active", [True, False])
def test_events_for_unknown_or_inactive_accounts_are_dropped(account, active):
    ChannelAccount.objects.filter(id=account.id).update(is_active=active)

    delivery = deliver(
        whatsapp(messages=[text("wamid.1")], account_id="pn1" if not active else "pn9")
    )

    assert (delivery.state, delivery.error_code) == ("IGNORED", "unknown_account")
    assert not ChannelIdentity.objects.exists()


def test_status_events_only_move_a_message_forward(account):
    deliver(whatsapp(messages=[text("wamid.in")]))
    conversation = Conversation.objects.get()
    sent = Message.objects.create(
        conversation=conversation,
        channel_account=account,
        direction="OUTBOUND",
        state="SENT",
        provider_message_id="wamid.out",
        client_request_key="00000000-0000-4000-8000-000000000001",
    )

    deliver(whatsapp(statuses=[status("wamid.out", "read")]))
    deliver(whatsapp(statuses=[status("wamid.out", "delivered"), status("wamid.out", "failed", 1)]))

    sent.refresh_from_db()
    assert (sent.state, sent.error_code) == ("READ", None)
    assert sent.provider_confirmed_at == NOW
    assert MessageEvent.objects.filter(message=sent).count() == 3


def test_a_failure_before_delivery_marks_the_message_failed(account):
    deliver(whatsapp(messages=[text("wamid.in")]))
    pending = Message.objects.create(
        conversation=Conversation.objects.get(),
        channel_account=account,
        direction="OUTBOUND",
        state="PENDING",
        provider_message_id="wamid.out",
        client_request_key="00000000-0000-4000-8000-000000000002",
    )

    deliver(whatsapp(statuses=[status("wamid.out", "failed", 131047)]))

    pending.refresh_from_db()
    assert (pending.state, pending.error_code, pending.provider_confirmed_at) == (
        "FAILED",
        "131047",
        None,
    )


def test_status_for_an_unknown_message_is_kept_unmatched_once(account):
    payload = whatsapp(statuses=[status("wamid.x", "delivered")])
    deliver(payload)
    deliver({**payload, "entry": payload["entry"] * 2})

    event = MessageEvent.objects.get()
    assert (event.message, event.provider_message_id, event.event_type) == (
        None,
        "wamid.x",
        "DELIVERED",
    )


def test_a_failing_delivery_rolls_back_and_can_be_replayed(account, monkeypatch):
    body = json.dumps(whatsapp(messages=[text("wamid.1"), text("wamid.2")])).encode()
    delivery = services.store_webhook(provider="META_WHATSAPP", body=body, signature=sign(body))
    real = services._receive
    calls = []

    def flaky(**kwargs):
        calls.append(1)
        if len(calls) == 2:
            raise RuntimeError("db hiccup")
        real(**kwargs)

    monkeypatch.setattr(services, "_receive", flaky)
    with pytest.raises(RuntimeError):
        services.process_webhook(delivery=delivery)

    delivery.refresh_from_db()
    assert (delivery.state, delivery.error_code, delivery.attempts) == ("FAILED", "RuntimeError", 1)
    assert not Message.objects.exists()

    assert services.process_webhook(delivery=delivery).state == "PROCESSED"
    assert Message.objects.count() == 2
    assert delivery.attempts + 1 == WebhookDelivery.objects.get().attempts


@pytest.mark.parametrize("source", ["META_INSTAGRAM", "META_MESSENGER", "META_LEADGEN"])
def test_sources_without_a_parser_stay_received_for_later(account, source):
    body = b'{"object": "instagram", "entry": []}'
    delivery = services.store_webhook(provider=source, body=body, signature=sign(body))

    assert services.process_webhook(delivery=delivery).state == "RECEIVED"
