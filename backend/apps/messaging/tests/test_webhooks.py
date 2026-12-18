import hashlib
import hmac
import json
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from django.db import connection
from django_tasks_db.models import DBTaskResult

from apps.integrations import providers
from apps.integrations.meta import (
    FakeInstagramMessaging,
    FakeMessengerMessaging,
    InstagramAccessProfile,
    InstagramAccountType,
    InstagramHistoryAvailability,
    InstagramMessagePermission,
)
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


@pytest.fixture
def instagram_account():
    return ChannelAccount.objects.create(
        provider="INSTAGRAM", external_account_id="ig-account-fictional", label="Instagram fictício"
    )


@pytest.fixture
def messenger_page():
    return ChannelAccount.objects.create(
        provider="MESSENGER", external_account_id="page-fictional-a", label="Página fictícia"
    )


@pytest.fixture
def messenger_adapter(monkeypatch):
    adapter = FakeMessengerMessaging(now=lambda: NOW)
    monkeypatch.setattr(providers, "messaging", lambda provider=None: adapter)
    return adapter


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


def instagram(*, messages=(), account_id="ig-account-fictional", nonce=None) -> dict:
    """A fictional Instagram Messaging webhook with only the fields the bridge projects."""
    payload = {
        "object": "instagram",
        "entry": [{"id": account_id, "messaging": list(messages)}],
    }
    if nonce is not None:
        payload["nonce"] = nonce  # makes a provider retry a distinct signed delivery
    return payload


def instagram_message(
    message_id,
    *,
    sender="ig-participant-fictional",
    username="perfil_ficticio",
    body="Mensagem fictícia no Instagram.",
    at=NOW,
    echo=False,
    attachment=None,
):
    message = {"mid": message_id, "is_echo": echo}
    if attachment is None:
        message["text"] = body
    else:
        message["attachments"] = [attachment]
    return {
        "sender": {"id": sender, "username": username},
        "recipient": {"id": "ig-account-fictional"},
        "timestamp": str(int(at.timestamp() * 1000)),
        "message": message,
    }


def deliver_instagram(payload: dict) -> WebhookDelivery:
    body = json.dumps(payload).encode()
    delivery = services.store_webhook(provider="META_INSTAGRAM", body=body, signature=sign(body))
    return services.process_webhook(delivery=delivery)


def messenger(*, messages=(), page_id="page-fictional-a", nonce=None) -> dict:
    """A fictional Messenger Page webhook with only fields the bridge projects."""
    payload = {
        "object": "page",
        "entry": [{"id": page_id, "messaging": list(messages)}],
    }
    if nonce is not None:
        payload["nonce"] = nonce  # makes a provider retry a distinct signed delivery
    return payload


def messenger_message(
    message_id,
    *,
    sender="messenger-participant-fictional",
    recipient="page-fictional-a",
    display_name="Participante fictício",
    body="Mensagem fictícia no Messenger.",
    at=NOW,
    echo=False,
):
    return {
        "sender": {"id": sender, "name": display_name},
        "recipient": {"id": recipient},
        "timestamp": str(int(at.timestamp() * 1000)),
        "message": {"mid": message_id, "text": body, "is_echo": echo},
    }


def deliver_messenger(payload: dict) -> WebhookDelivery:
    body = json.dumps(payload).encode()
    delivery = services.store_webhook(provider="META_MESSENGER", body=body, signature=sign(body))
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


def test_case8_instagram_inbound_projects_an_unlinked_conversation_and_history_item(
    instagram_account,
):
    delivery = deliver_instagram(instagram(messages=[instagram_message("ig-mid-8")]))

    assert delivery.state == "PROCESSED"
    identity = ChannelIdentity.objects.get(channel_account=instagram_account)
    assert (
        identity.external_identity_id,
        identity.display_handle,
        identity.link_state,
        identity.contact_id,
    ) == ("ig-participant-fictional", "perfil_ficticio", "UNLINKED", None)
    conversation = Conversation.objects.get(channel_identity=identity)
    assert (conversation.unread_count, conversation.unread_revision, conversation.waiting_on) == (
        1,
        1,
        "CLINIC",
    )
    message = Message.objects.get()
    assert (message.conversation_id, message.kind, message.body, message.state) == (
        conversation.id,
        "TEXT",
        "Mensagem fictícia no Instagram.",
        "RECEIVED",
    )


def test_case9_instagram_participant_id_is_stable_when_usernames_change_or_collide(
    instagram_account,
):
    deliver_instagram(
        instagram(messages=[instagram_message("ig-mid-9-first", username="perfil_antigo")])
    )
    original = ChannelIdentity.objects.get(channel_account=instagram_account)

    deliver_instagram(
        instagram(
            messages=[
                instagram_message(
                    "ig-mid-9-renamed", username="perfil_novo", body="Segunda mensagem fictícia."
                )
            ]
        )
    )
    deliver_instagram(
        instagram(
            messages=[
                instagram_message(
                    "ig-mid-9-other",
                    sender="ig-participant-fictional-other",
                    username="perfil_novo",
                    body="Mensagem de outra identidade fictícia.",
                )
            ]
        )
    )

    original.refresh_from_db()
    other = ChannelIdentity.objects.get(external_identity_id="ig-participant-fictional-other")
    assert original.display_handle == other.display_handle == "perfil_novo"
    assert original.id != other.id
    assert Conversation.objects.filter(channel_identity=original).count() == 1
    assert Conversation.objects.filter(channel_identity=other).count() == 1


def test_case10_instagram_replays_duplicate_messages_and_self_echoes_do_not_inflate_state(
    instagram_account,
):
    first = instagram_message("ig-mid-10-inbound")
    deliver_instagram(instagram(messages=[first]))
    deliver_instagram(instagram(messages=[first], nonce="distinct-delivery-10"))
    conversation = Conversation.objects.get()
    Message.objects.create(
        conversation=conversation,
        channel_account=instagram_account,
        direction="OUTBOUND",
        state="SENT",
        body="Resposta fictícia.",
        provider_message_id="ig-mid-10-outbound",
        client_request_key=uuid.UUID("00000000-0000-4000-8000-000000000010"),
        sent_at=NOW,
    )
    deliver_instagram(
        instagram(
            messages=[instagram_message("ig-mid-10-outbound", body="Resposta fictícia.", echo=True)]
        )
    )

    conversation.refresh_from_db()
    assert Message.objects.filter(direction="INBOUND").count() == 1
    assert Message.objects.filter(direction="OUTBOUND").count() == 1
    assert (conversation.unread_count, conversation.unread_revision, conversation.waiting_on) == (
        1,
        1,
        "CLINIC",
    )


def test_instagram_empty_participant_or_message_ids_are_ignored(instagram_account):
    delivery = deliver_instagram(
        instagram(
            messages=[
                instagram_message("ig-mid-empty-sender", sender=""),
                instagram_message("", sender="ig-participant-empty-message"),
                instagram_message("ig-mid-space-sender", sender=" "),
                instagram_message(" ", sender="ig-participant-space-message"),
            ]
        )
    )

    assert (delivery.state, delivery.error_code) == ("IGNORED", "no_events")
    assert not ChannelIdentity.objects.filter(channel_account=instagram_account).exists()
    assert not Message.objects.filter(channel_account=instagram_account).exists()


def test_a_malformed_instagram_timestamp_does_not_discard_a_valid_sibling(
    instagram_account, monkeypatch
):
    adapter = FakeInstagramMessaging(now=lambda: NOW)
    monkeypatch.setattr(providers, "messaging", lambda provider=None: adapter)
    malformed = instagram_message("ig-mid-overflow")
    malformed["timestamp"] = "999999999999999999999999999999999999"

    delivery = deliver_instagram(
        instagram(messages=[malformed, instagram_message("ig-mid-valid-sibling")])
    )

    assert delivery.state == "PROCESSED"
    assert list(
        Message.objects.filter(channel_account=instagram_account).values_list(
            "provider_message_id", flat=True
        )
    ) == ["ig-mid-valid-sibling"]


def test_an_old_instagram_replay_cannot_restore_an_old_username(instagram_account):
    old = instagram_message(
        "ig-mid-old-handle", username="perfil_antigo", at=NOW - timedelta(minutes=1)
    )
    deliver_instagram(instagram(messages=[old]))
    deliver_instagram(
        instagram(messages=[instagram_message("ig-mid-new-handle", username="perfil_novo")])
    )
    deliver_instagram(instagram(messages=[old], nonce="old-replay-handle"))

    assert (
        ChannelIdentity.objects.get(channel_account=instagram_account).display_handle
        == "perfil_novo"
    )


def test_a_future_instagram_inbound_is_ignored_before_it_can_poison_reply_eligibility(
    instagram_account, monkeypatch
):
    adapter = FakeInstagramMessaging(now=lambda: NOW)
    monkeypatch.setattr(providers, "messaging", lambda provider=None: adapter)
    deliver_instagram(
        instagram(messages=[instagram_message("ig-mid-future", at=NOW + timedelta(minutes=1))])
    )
    deliver_instagram(instagram(messages=[instagram_message("ig-mid-current", at=NOW)]))

    conversation = Conversation.objects.get(channel_identity__channel_account=instagram_account)
    assert list(conversation.messages.values_list("provider_message_id", flat=True)) == [
        "ig-mid-current"
    ]
    assert conversation.last_inbound_at == NOW
    adapter.send_text(
        account_id=instagram_account.external_account_id,
        recipient_id="ig-participant-fictional",
        body="Resposta fictícia.",
        request_key=uuid.UUID("00000000-0000-4000-8000-000000000011"),
        last_inbound_at=conversation.last_inbound_at,
    )


def test_case14_instagram_inbound_appends_to_local_history_across_a_declared_provider_gap(
    instagram_account, monkeypatch
):
    adapter = FakeInstagramMessaging(
        now=lambda: NOW, history_availability=InstagramHistoryAvailability.PARTIAL
    )
    monkeypatch.setattr(providers, "messaging", lambda provider=None: adapter)
    assert adapter.history_report().gap_declared is True
    deliver_instagram(
        instagram(messages=[instagram_message("ig-mid-14-earlier", at=NOW - timedelta(minutes=1))])
    )

    adapter.history_availability = InstagramHistoryAvailability.UNAVAILABLE
    deliver_instagram(
        instagram(
            messages=[
                instagram_message(
                    "ig-mid-14-later",
                    body="Mensagem fictícia posterior.",
                    at=NOW,
                )
            ]
        )
    )

    conversation = Conversation.objects.get()
    assert adapter.history_report().gap_declared is True
    assert list(
        conversation.messages.order_by("sent_at", "id").values_list(
            "provider_message_id", flat=True
        )
    ) == ["ig-mid-14-earlier", "ig-mid-14-later"]


def test_instagram_inbound_is_not_projected_when_the_mock_access_is_unavailable(
    instagram_account, monkeypatch
):
    adapter = FakeInstagramMessaging(
        access_profile=InstagramAccessProfile(
            account_type=InstagramAccountType.PROFESSIONAL,
            message_permission=InstagramMessagePermission.MISSING,
        )
    )
    monkeypatch.setattr(providers, "messaging", lambda provider=None: adapter)

    delivery = deliver_instagram(instagram(messages=[instagram_message("ig-mid-unavailable")]))

    assert (delivery.state, delivery.error_code) == ("IGNORED", "no_events")
    assert not ChannelIdentity.objects.filter(channel_account=instagram_account).exists()


def test_case15_instagram_injection_shaped_fields_stay_inert_and_unsupported_content_is_safe(
    instagram_account,
):
    injection_handle = "<img src=x onerror=alert('fictional')>"
    injection_text = "<script>fictional()</script>; DROP TABLE messages; ${7 * 7}"
    raw_unsupported = "private-raw-provider-payload-fictional-15"
    deliver_instagram(
        instagram(
            messages=[
                instagram_message("ig-mid-15-text", username=injection_handle, body=injection_text),
                instagram_message(
                    "ig-mid-15-unsupported",
                    username=injection_handle,
                    attachment={"type": "image", "payload": {"url": raw_unsupported}},
                ),
            ]
        )
    )

    identity = ChannelIdentity.objects.get(channel_account=instagram_account)
    text_message = Message.objects.get(provider_message_id="ig-mid-15-text")
    unsupported_message = Message.objects.get(provider_message_id="ig-mid-15-unsupported")
    assert identity.display_handle == injection_handle
    assert text_message.body == injection_text
    assert (unsupported_message.kind, unsupported_message.body, unsupported_message.media) == (
        "UNSUPPORTED",
        "Conteúdo não suportado.",
        None,
    )
    assert raw_unsupported not in unsupported_message.body


def test_case16_missing_conversation_history_and_reply_have_the_same_safe_not_found_outcome(
    staff_client,
):
    missing = uuid.UUID("00000000-0000-4000-8000-000000000016")

    history = staff_client.get(f"/api/v1/conversations/{missing}/messages")
    reply = staff_client.post(
        f"/api/v1/conversations/{missing}/messages",
        {"body": "Resposta fictícia.", "client_request_key": str(uuid.uuid4())},
        content_type="application/json",
    )

    assert history.status_code == reply.status_code == 404
    assert history.json() == reply.json()


def test_case5_messenger_inbound_projects_an_unlinked_conversation_and_history_item(
    messenger_page, messenger_adapter
):
    delivery = deliver_messenger(messenger(messages=[messenger_message("ms-mid-5")]))

    assert delivery.state == "PROCESSED"
    identity = ChannelIdentity.objects.get(channel_account=messenger_page)
    assert (
        identity.external_identity_id,
        identity.display_handle,
        identity.link_state,
        identity.contact_id,
    ) == ("messenger-participant-fictional", "Participante fictício", "UNLINKED", None)
    conversation = Conversation.objects.get(channel_identity=identity)
    assert (conversation.unread_count, conversation.unread_revision, conversation.waiting_on) == (
        1,
        1,
        "CLINIC",
    )
    message = Message.objects.get()
    assert (message.conversation_id, message.kind, message.body, message.state) == (
        conversation.id,
        "TEXT",
        "Mensagem fictícia no Messenger.",
        "RECEIVED",
    )


def test_case6_messenger_participant_identity_is_page_scoped_and_stable_when_names_collide(
    messenger_page, messenger_adapter
):
    deliver_messenger(
        messenger(messages=[messenger_message("ms-mid-6-first", display_name="Nome antigo")])
    )
    original = ChannelIdentity.objects.get(channel_account=messenger_page)

    deliver_messenger(
        messenger(
            messages=[
                messenger_message(
                    "ms-mid-6-renamed",
                    display_name="Nome partilhado",
                    body="Segunda mensagem fictícia.",
                )
            ]
        )
    )
    deliver_messenger(
        messenger(
            messages=[
                messenger_message(
                    "ms-mid-6-other",
                    sender="messenger-participant-fictional-other",
                    display_name="Nome partilhado",
                    body="Mensagem de outra identidade fictícia.",
                )
            ]
        )
    )
    other_page = ChannelAccount.objects.create(
        provider="MESSENGER", external_account_id="page-fictional-b", label="Outra página fictícia"
    )
    deliver_messenger(
        messenger(
            page_id=other_page.external_account_id,
            messages=[
                messenger_message(
                    "ms-mid-6-other-page",
                    recipient=other_page.external_account_id,
                    display_name="Nome partilhado",
                    body="Mensagem da outra página fictícia.",
                )
            ],
        )
    )

    original.refresh_from_db()
    other = ChannelIdentity.objects.get(
        external_identity_id="messenger-participant-fictional-other"
    )
    same_participant_other_page = ChannelIdentity.objects.get(channel_account=other_page)
    assert (
        original.display_handle
        == other.display_handle
        == same_participant_other_page.display_handle
        == "Nome partilhado"
    )
    assert len({original.id, other.id, same_participant_other_page.id}) == 3
    assert Conversation.objects.filter(channel_identity=original).count() == 1
    assert Conversation.objects.filter(channel_identity=other).count() == 1
    assert Conversation.objects.filter(channel_identity=same_participant_other_page).count() == 1


def test_case6_messenger_ignores_messages_addressed_to_another_page(
    messenger_page, messenger_adapter
):
    delivery = deliver_messenger(
        messenger(
            messages=[
                messenger_message(
                    "ms-mid-6-wrong-page",
                    recipient="page-fictional-other",
                )
            ]
        )
    )

    assert (delivery.state, delivery.error_code) == ("IGNORED", "no_events")
    assert not ChannelIdentity.objects.exists()
    assert not Conversation.objects.exists()
    assert not Message.objects.exists()


def test_case6_messenger_replays_duplicate_messages_and_self_echoes_do_not_inflate_state(
    messenger_page, messenger_adapter
):
    first = messenger_message("ms-mid-6-inbound")
    deliver_messenger(messenger(messages=[first]))
    deliver_messenger(messenger(messages=[first], nonce="distinct-delivery-6"))
    conversation = Conversation.objects.get()
    Message.objects.create(
        conversation=conversation,
        channel_account=messenger_page,
        direction="OUTBOUND",
        state="SENT",
        body="Resposta fictícia.",
        provider_message_id="ms-mid-6-outbound",
        client_request_key=uuid.UUID("00000000-0000-4000-8000-000000000021"),
        sent_at=NOW,
    )
    deliver_messenger(
        messenger(
            messages=[messenger_message("ms-mid-6-outbound", body="Resposta fictícia.", echo=True)]
        )
    )

    conversation.refresh_from_db()
    assert Message.objects.filter(direction="INBOUND").count() == 1
    assert Message.objects.filter(direction="OUTBOUND").count() == 1
    assert (conversation.unread_count, conversation.unread_revision, conversation.waiting_on) == (
        1,
        1,
        "CLINIC",
    )


@pytest.mark.parametrize("source", ["META_LEADGEN"])
def test_sources_without_a_parser_stay_received_for_later(account, source):
    body = b'{"object": "instagram", "entry": []}'
    delivery = services.store_webhook(provider=source, body=body, signature=sign(body))

    assert services.process_webhook(delivery=delivery).state == "RECEIVED"
