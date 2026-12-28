import hashlib
import hmac
import json
import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from apps.accounts.models import GoogleCalendarConnection, User
from apps.contacts.models import Contact
from apps.core.models import AuditEvent
from apps.integrations import meta_client, providers
from apps.integrations.errors import ProviderUnavailable
from apps.messaging import services
from apps.messaging.models import (
    ChannelAccount,
    ChannelIdentity,
    Conversation,
    Message,
    MessageEvent,
    Provider,
    WebhookDelivery,
)
from apps.messaging.services import process_webhook
from apps.scheduling.models import Appointment, AppointmentState, Calendar

FROZEN_NOW = datetime(2026, 9, 24, 10, 0, tzinfo=UTC)
APP_SECRET = "fictional-meta-app-secret"


@pytest.fixture(autouse=True)
def official_parser_contract(settings):
    # These merged tests exercise the official payload parser, never the text-only fake.
    settings.INTEGRATIONS = "live"
    providers.reset()
    yield
    providers.reset()


def _sign(body: bytes) -> str:
    return "sha256=" + hmac.new(APP_SECRET.encode(), body, hashlib.sha256).hexdigest()


@pytest.fixture
def ig_account(db):
    return ChannelAccount.objects.create(
        provider=Provider.INSTAGRAM,
        external_account_id="178414000000001",
        label="Instagram Elpes",
    )


@pytest.fixture
def fb_account(db):
    return ChannelAccount.objects.create(
        provider=Provider.MESSENGER,
        external_account_id="100020003000400",
        label="Messenger Elpes",
    )


@pytest.mark.django_db
def test_signed_instagram_webhook_route_processes_and_deduplicates_replays(
    client, settings, monkeypatch, ig_account
):
    from apps.messaging import tasks

    settings.META_APP_SECRET = APP_SECRET
    enqueued = []
    monkeypatch.setattr(tasks, "process_webhook", SimpleNamespace(enqueue=enqueued.append))
    payload = {
        "object": "instagram",
        "entry": [
            {
                "id": ig_account.external_account_id,
                "time": 1790244000000,
                "messaging": [
                    {
                        "sender": {"id": "ig-user-1"},
                        "recipient": {"id": ig_account.external_account_id},
                        "timestamp": 1790244000000,
                        "message": {"mid": "m_ig_text_1", "text": "Olá pelo Instagram"},
                    },
                    {
                        "sender": {"id": "ig-user-1"},
                        "recipient": {"id": ig_account.external_account_id},
                        "timestamp": 1790244060000,
                        "message": {
                            "mid": "m_ig_media_1",
                            "attachments": [{"type": "image", "payload": {"url": "https://x"}}],
                        },
                    },
                    {
                        "sender": {"id": ig_account.external_account_id},
                        "recipient": {"id": "ig-user-1"},
                        "timestamp": 1790244120000,
                        "message": {"mid": "m_ig_echo_1", "text": "eco", "is_echo": True},
                    },
                ],
            }
        ],
    }
    raw = json.dumps(payload).encode()
    res = client.post(
        "/api/v1/webhooks/meta/instagram",
        raw,
        content_type="application/json",
        HTTP_X_HUB_SIGNATURE_256=_sign(raw),
    )
    assert res.status_code == 200
    delivery = WebhookDelivery.objects.get(provider=WebhookDelivery.Source.META_INSTAGRAM)
    assert enqueued == [str(delivery.id)]
    assert services.process_webhook(delivery=delivery).state == WebhookDelivery.State.PROCESSED

    # Second distinct delivery carrying the same message ID must not duplicate or inflate unread.
    replay_payload = {
        "object": "instagram",
        "entry": [
            {
                "id": ig_account.external_account_id,
                "time": 1790244200000,
                "messaging": [
                    {
                        "sender": {"id": "ig-user-1"},
                        "recipient": {"id": ig_account.external_account_id},
                        "timestamp": 1790244000000,
                        "message": {"mid": "m_ig_text_1", "text": "Olá pelo Instagram"},
                    }
                ],
            }
        ],
    }
    replay_raw = json.dumps(replay_payload).encode()
    assert (
        client.post(
            "/api/v1/webhooks/meta/instagram",
            replay_raw,
            content_type="application/json",
            HTTP_X_HUB_SIGNATURE_256=_sign(replay_raw),
        ).status_code
        == 200
    )
    for d in WebhookDelivery.objects.filter(state=WebhookDelivery.State.RECEIVED):
        services.process_webhook(delivery=d)

    identity = ChannelIdentity.objects.get(
        channel_account=ig_account, external_identity_id="ig-user-1"
    )
    assert identity.link_state == ChannelIdentity.LinkState.UNLINKED
    conversation = Conversation.objects.get(channel_identity=identity)
    assert conversation.unread_count == 2
    assert conversation.waiting_on == Conversation.WaitingOn.CLINIC
    msgs = list(Message.objects.filter(conversation=conversation).order_by("sent_at"))
    assert [(m.kind, m.body, m.provider_message_id) for m in msgs] == [
        ("TEXT", "Olá pelo Instagram", "m_ig_text_1"),
        ("MEDIA", "", "m_ig_media_1"),
    ]
    assert msgs[1].media == {"type": "image"}


@pytest.mark.django_db
def test_signed_messenger_route_parses_mixed_batch_extreme_timestamp_and_long_mid(
    client, settings, monkeypatch, fb_account
):
    from apps.messaging import tasks

    settings.META_APP_SECRET = APP_SECRET
    enqueued = []
    monkeypatch.setattr(tasks, "process_webhook", SimpleNamespace(enqueue=enqueued.append))
    long_mid = "m_" + "x" * 193  # 195 chars -> raw + ":DELIVERED" exceeds 200 chars
    oversized_mid = "m_" + "z" * 199  # 201 chars -> exceeds DB column, must be skipped cleanly
    identity = ChannelIdentity.objects.create(
        channel_account=fb_account, external_identity_id="psid-1"
    )
    conversation = Conversation.objects.create(channel_identity=identity)
    outbound = Message.objects.create(
        conversation=conversation,
        channel_account=fb_account,
        direction=Message.Direction.OUTBOUND,
        body="Olá",
        state=Message.State.SENT,
        provider_message_id=long_mid,
        client_request_key=uuid.uuid4(),
    )

    payload = {
        "object": "page",
        "entry": [
            {
                "id": fb_account.external_account_id,
                "time": 1790244000000,
                "changes": [{"field": "leadgen", "value": {"leadgen_id": "999"}}],
                "messaging": [
                    {
                        "sender": {"id": "psid-1"},
                        "recipient": {"id": fb_account.external_account_id},
                        "timestamp": 10**20,  # extreme out-of-range timestamp -> skipped
                        "message": {"mid": "m_bad_ts", "text": "ignorar"},
                    },
                    {
                        "sender": {"id": "s" * 201},
                        "recipient": {"id": fb_account.external_account_id},
                        "timestamp": 1790244000000,
                        "message": {"mid": "m_bad_sender", "text": "ignorar"},
                    },
                    {
                        "sender": {"id": "psid-1"},
                        "recipient": {"id": fb_account.external_account_id},
                        "timestamp": 1790244000000,
                        "message": {"mid": "m_fb_in_1", "text": "Quero marcar"},
                    },
                    {
                        "sender": {"id": "psid-1"},
                        "recipient": {"id": fb_account.external_account_id},
                        "timestamp": 1790244030000,
                        "postback": {"mid": "m_fb_pb_1", "title": "Confirmar", "payload": "OK"},
                    },
                    {
                        "sender": {"id": "psid-1"},
                        "recipient": {"id": fb_account.external_account_id},
                        "timestamp": 1790244060000,
                        "delivery": {"mids": [long_mid, oversized_mid], "watermark": 1790244060000},
                    },
                    {
                        "sender": {"id": fb_account.external_account_id},
                        "recipient": {"id": "psid-1"},
                        "timestamp": 1790244090000,
                        "message": {"mid": "m_fb_echo", "text": "eco", "is_echo": True},
                    },
                ],
            }
        ],
    }
    raw = json.dumps(payload).encode()
    res = client.post(
        "/api/v1/webhooks/meta/messenger",
        raw,
        content_type="application/json",
        HTTP_X_HUB_SIGNATURE_256=_sign(raw),
    )
    assert res.status_code == 200
    delivery = WebhookDelivery.objects.get(provider=WebhookDelivery.Source.META_MESSENGER)
    assert enqueued == [str(delivery.id)]
    assert services.process_webhook(delivery=delivery).state == WebhookDelivery.State.PROCESSED

    # Second Messenger delivery with the same mid must not duplicate or inflate unread.
    replay_raw = json.dumps(
        {
            "object": "page",
            "entry": [
                {
                    "id": fb_account.external_account_id,
                    "time": 1790244200000,
                    "messaging": [
                        {
                            "sender": {"id": "psid-1"},
                            "recipient": {"id": fb_account.external_account_id},
                            "timestamp": 1790244000000,
                            "message": {"mid": "m_fb_in_1", "text": "Quero marcar"},
                        }
                    ],
                }
            ],
        }
    ).encode()
    assert (
        client.post(
            "/api/v1/webhooks/meta/messenger",
            replay_raw,
            content_type="application/json",
            HTTP_X_HUB_SIGNATURE_256=_sign(replay_raw),
        ).status_code
        == 200
    )
    for d in WebhookDelivery.objects.filter(state=WebhookDelivery.State.RECEIVED):
        services.process_webhook(delivery=d)

    outbound.refresh_from_db()
    conversation.refresh_from_db()
    assert outbound.state == Message.State.DELIVERED
    assert conversation.unread_count == 2
    event = MessageEvent.objects.get(provider_message_id=long_mid)
    assert len(event.event_key) <= 200
    assert not MessageEvent.objects.filter(provider_message_id=oversized_mid).exists()
    inbound = list(
        Message.objects.filter(
            conversation=conversation, direction=Message.Direction.INBOUND
        ).order_by("sent_at")
    )
    assert [(m.kind, m.body, m.provider_message_id) for m in inbound] == [
        ("TEXT", "Quero marcar", "m_fb_in_1"),
        ("INTERACTIVE_REPLY", "Confirmar", "m_fb_pb_1"),
    ]


@pytest.mark.django_db
def test_cross_channel_object_mismatch_is_ignored(ig_account):
    wrong = WebhookDelivery.objects.create(
        provider=WebhookDelivery.Source.META_INSTAGRAM,
        dedupe_key="ig-wrong-object-1",
        payload={
            "object": "page",
            "entry": [
                {
                    "id": ig_account.external_account_id,
                    "messaging": [
                        {
                            "sender": {"id": "psid-x"},
                            "recipient": {"id": ig_account.external_account_id},
                            "timestamp": 1790244000000,
                            "message": {"mid": "m_wrong", "text": "oops"},
                        }
                    ],
                }
            ],
        },
    )
    res = services.process_webhook(delivery=wrong)
    assert (res.state, res.error_code) == (WebhookDelivery.State.IGNORED, "no_events")
    assert not Message.objects.exists()


@pytest.mark.django_db
@pytest.mark.parametrize("channel", [Provider.INSTAGRAM, Provider.MESSENGER])
def test_live_send_text_posts_meta_send_api_and_reconciles_lost_response_via_echo_metadata(
    monkeypatch, time_machine, ig_account, fb_account, channel
):
    from apps.integrations import meta_client

    time_machine.move_to(FROZEN_NOW, tick=False)
    actor = User.objects.create_user(
        username=f"staff-{channel.lower()}", password="fictional-password-1"
    )
    account = ig_account if channel == Provider.INSTAGRAM else fb_account
    identity = ChannelIdentity.objects.create(
        channel_account=account, external_identity_id="recipient-123"
    )
    conversation = Conversation.objects.create(
        channel_identity=identity,
        assigned_to=actor,
        last_inbound_at=FROZEN_NOW - timedelta(minutes=10),
    )

    calls = []

    def fake_exchange(host, method, path, headers, body):
        calls.append((host, method, path, headers["Authorization"], json.loads(body.decode())))
        return 200, json.dumps(
            {"recipient_id": "recipient-123", "message_id": "m_sent_99"}
        ).encode()

    monkeypatch.setattr(meta_client, "_exchange", fake_exchange)
    monkeypatch.setattr(
        providers,
        "messaging",
        lambda provider=None: meta_client.MetaMessaging(
            access_token="fictional-meta-token",
            graph_version="v22.0",
            page_id="page-linked-99",
            page_access_token="fictional-page-token",
            now=lambda: FROZEN_NOW,
        ),
    )

    key = uuid.uuid4()
    sent = services.send_message(
        conversation=conversation,
        body="Resposta de teste",
        client_request_key=key,
        actor=actor,
    )

    assert sent.state == Message.State.SENT
    assert sent.provider_message_id == "m_sent_99"
    assert len(calls) == 1
    host, method, path, auth, payload = calls[0]
    assert host == "graph.facebook.com"
    assert method == "POST"
    expected_target = (
        "page-linked-99" if channel == Provider.INSTAGRAM else account.external_account_id
    )
    assert path == f"/v22.0/{expected_target}/messages"
    assert auth == "Bearer fictional-page-token"
    assert payload == {
        "recipient": {"id": "recipient-123"},
        "messaging_type": "RESPONSE",
        "message": {"text": "Resposta de teste", "metadata": str(key)},
    }

    # Lost HTTP response on Messenger/IG is reconciled by echo metadata + delivery receipt.
    lost_key = uuid.uuid4()
    lost_calls = []

    def failing_exchange(host, method, path, headers, body):
        lost_calls.append(path)
        raise ProviderUnavailable()

    monkeypatch.setattr(meta_client, "_exchange", failing_exchange)
    pending = services.send_message(
        conversation=conversation,
        body="Resposta perdida",
        client_request_key=lost_key,
        actor=actor,
    )
    assert pending.state == Message.State.UNKNOWN
    assert len(lost_calls) == 1

    # Same-key retry makes 0 additional POSTs.
    services.send_message(
        conversation=conversation,
        body="Resposta perdida",
        client_request_key=lost_key,
        actor=actor,
    )
    assert len(lost_calls) == 1

    # Echo webhook with metadata + delivery receipt reconciles the original row to DELIVERED.
    source = (
        WebhookDelivery.Source.META_INSTAGRAM
        if channel == Provider.INSTAGRAM
        else WebhookDelivery.Source.META_MESSENGER
    )
    obj = "instagram" if channel == Provider.INSTAGRAM else "page"
    status_event = (
        {"read": {"mid": f"m_reconciled_{channel}"}}
        if channel == Provider.INSTAGRAM
        else {"delivery": {"mids": [f"m_reconciled_{channel}"]}}
    )
    echo_delivery = WebhookDelivery.objects.create(
        provider=source,
        dedupe_key=f"echo-reconcile-{channel}",
        payload={
            "object": obj,
            "entry": [
                {
                    "id": account.external_account_id,
                    "messaging": [
                        {
                            "sender": {"id": account.external_account_id},
                            "recipient": {"id": "recipient-123"},
                            "timestamp": 1790244100000,
                            "message": {
                                "mid": f"m_reconciled_{channel}",
                                "text": "Resposta perdida",
                                "is_echo": True,
                                "metadata": str(lost_key),
                            },
                        },
                        {
                            "sender": {"id": "recipient-123"},
                            "recipient": {"id": account.external_account_id},
                            "timestamp": 1790244110000,
                            **status_event,
                        },
                    ],
                }
            ],
        },
    )
    services.process_webhook(delivery=echo_delivery)
    pending.refresh_from_db()
    expected_state = (
        Message.State.READ if channel == Provider.INSTAGRAM else Message.State.DELIVERED
    )
    assert pending.state == expected_state
    assert pending.provider_message_id == f"m_reconciled_{channel}"
    assert pending.error_code is None
    assert len(lost_calls) == 1


@pytest.mark.django_db
def test_classify_reply_enforces_shared_visibility_contact_match_and_leaves_appointment_unchanged(
    staff_client, ig_account, time_machine
):
    time_machine.move_to(FROZEN_NOW, tick=False)
    staff = User.objects.first()
    other_staff = User.objects.create_user(
        username="other-staff-classify", password="fictional-password-1"
    )
    contact = Contact.objects.create(display_name="Mariana Costa", source="MANUAL")
    other_contact = Contact.objects.create(display_name="João Mendes", source="MANUAL")
    calendar = Calendar.objects.create(google_calendar_id="cal-1", label="Clínica")
    shared_appt = Appointment.objects.create(
        calendar=calendar,
        contact=contact,
        created_by=staff,
        state=AppointmentState.CONFIRMED,
        starts_at=FROZEN_NOW + timedelta(days=1),
        ends_at=FROZEN_NOW + timedelta(days=1, minutes=30),
        client_request_key=uuid.uuid4(),
    )
    other_contact_appt = Appointment.objects.create(
        calendar=calendar,
        contact=other_contact,
        created_by=staff,
        state=AppointmentState.CONFIRMED,
        starts_at=FROZEN_NOW + timedelta(days=2),
        ends_at=FROZEN_NOW + timedelta(days=2, minutes=30),
        client_request_key=uuid.uuid4(),
    )
    personal_conn = GoogleCalendarConnection.objects.create(
        user=other_staff,
        google_subject="sub-other-1",
        account_email="other@example.invalid",
        refresh_token="fictional-refresh",
    )
    private_appt = Appointment.objects.create(
        personal_connection=personal_conn,
        google_subject_at_booking="sub-other-1",
        personal_google_calendar_id="primary",
        contact=contact,
        created_by=other_staff,
        state=AppointmentState.CONFIRMED,
        starts_at=FROZEN_NOW + timedelta(days=3),
        ends_at=FROZEN_NOW + timedelta(days=3, minutes=30),
        client_request_key=uuid.uuid4(),
    )
    identity = ChannelIdentity.objects.create(
        channel_account=ig_account,
        external_identity_id="ig-user-9",
        contact=contact,
        link_state="LINKED",
    )
    conversation = Conversation.objects.create(channel_identity=identity)
    inbound = Message.objects.create(
        conversation=conversation,
        channel_account=ig_account,
        direction=Message.Direction.INBOUND,
        body="Preciso remarcar para sexta",
        state=Message.State.RECEIVED,
        provider_message_id="m_in_classify",
    )
    outbound = Message.objects.create(
        conversation=conversation,
        channel_account=ig_account,
        direction=Message.Direction.OUTBOUND,
        body="Confirma?",
        state=Message.State.SENT,
        client_request_key=uuid.uuid4(),
    )

    # Happy path: shared clinic appointment for the same contact.
    res = staff_client.post(
        f"/api/v1/messages/{inbound.id}/classify",
        {
            "appointment": str(shared_appt.id),
            "reply": "CHANGE_REQUEST",
            "follow_up_owner": str(staff.id),
            "follow_up_due_at": (FROZEN_NOW + timedelta(hours=1)).isoformat(),
        },
        content_type="application/json",
    )
    assert res.status_code == 200
    assert res.json()["appointment"] == str(shared_appt.id)
    assert res.json()["appointment_reply"] == "CHANGE_REQUEST"
    # Read back from inbox API to prove classification persisted.
    thread_res = staff_client.get(f"/api/v1/conversations/{conversation.id}/messages")
    assert thread_res.status_code == 200
    classified = next(m for m in thread_res.json()["results"] if m["id"] == str(inbound.id))
    assert classified["appointment"] == str(shared_appt.id)
    assert classified["appointment_reply"] == "CHANGE_REQUEST"
    shared_appt.refresh_from_db()
    assert shared_appt.state == AppointmentState.CONFIRMED  # R-STATE-STAGE / RF-14
    assert AuditEvent.objects.filter(entity_id=inbound.id, action=AuditEvent.Action.UPDATE).exists()

    # Private appointment belonging to another staff member is hidden (404) so it never leaks.
    res_private = staff_client.post(
        f"/api/v1/messages/{inbound.id}/classify",
        {"appointment": str(private_appt.id), "reply": "CONFIRMED"},
        content_type="application/json",
    )
    assert res_private.status_code == 404

    # Appointment belonging to a different contact is refused.
    res_wrong_contact = staff_client.post(
        f"/api/v1/messages/{inbound.id}/classify",
        {"appointment": str(other_contact_appt.id), "reply": "CONFIRMED"},
        content_type="application/json",
    )
    assert res_wrong_contact.status_code == 400
    assert res_wrong_contact.json()["error"]["code"] == "appointment_contact_mismatch"

    # Outbound message refused.
    res_out = staff_client.post(
        f"/api/v1/messages/{outbound.id}/classify",
        {"appointment": str(shared_appt.id), "reply": "CONFIRMED"},
        content_type="application/json",
    )
    assert res_out.status_code == 400
    assert res_out.json()["error"]["code"] == "inbound_message_required"

    # Unknown appointment returns 404.
    res_missing = staff_client.post(
        f"/api/v1/messages/{inbound.id}/classify",
        {"appointment": str(uuid.uuid4()), "reply": "CONFIRMED"},
        content_type="application/json",
    )
    assert res_missing.status_code == 404


@pytest.mark.django_db
def test_messenger_delivery_without_timestamp_and_read_watermark_and_nul_sanitization():
    account = ChannelAccount.objects.create(
        provider=Provider.MESSENGER,
        external_account_id="100020003000499",
        label="Messenger Edge",
    )
    identity = ChannelIdentity.objects.create(
        channel_account=account, external_identity_id="psid-edge-1"
    )
    conversation = Conversation.objects.create(
        channel_identity=identity, last_inbound_at=datetime(2026, 9, 24, 10, 0, tzinfo=UTC)
    )
    out_before = Message.objects.create(
        conversation=conversation,
        channel_account=account,
        direction=Message.Direction.OUTBOUND,
        body="Antes",
        state=Message.State.SENT,
        provider_message_id="m_before_wm",
        sent_at=datetime(2026, 9, 24, 10, 1, tzinfo=UTC),
        client_request_key=uuid.uuid4(),
    )
    out_after = Message.objects.create(
        conversation=conversation,
        channel_account=account,
        direction=Message.Direction.OUTBOUND,
        body="Depois",
        state=Message.State.SENT,
        provider_message_id="m_after_wm",
        sent_at=datetime(2026, 9, 24, 10, 10, tzinfo=UTC),
        client_request_key=uuid.uuid4(),
    )

    wm_ms = int(datetime(2026, 9, 24, 10, 5, tzinfo=UTC).timestamp() * 1000)
    # 1. Messenger delivery without top-level item.timestamp (only delivery.watermark & entry.time).
    d_deliv = WebhookDelivery.objects.create(
        provider=WebhookDelivery.Source.META_MESSENGER,
        dedupe_key=f"msgr-deliv-{uuid.uuid4().hex}",
        payload={
            "object": "page",
            "entry": [
                {
                    "id": account.external_account_id,
                    "time": wm_ms,
                    "messaging": [
                        {
                            "sender": {"id": "psid-edge-1"},
                            "recipient": {"id": account.external_account_id},
                            "delivery": {"mids": ["m_before_wm"], "watermark": wm_ms},
                        }
                    ],
                }
            ],
        },
    )
    process_webhook(delivery=d_deliv)
    out_before.refresh_from_db()
    assert out_before.state == Message.State.DELIVERED

    # 2. Messenger read.watermark advances messages <= watermark and leaves later ones untouched.
    d_read = WebhookDelivery.objects.create(
        provider=WebhookDelivery.Source.META_MESSENGER,
        dedupe_key=f"msgr-read-{uuid.uuid4().hex}",
        payload={
            "object": "page",
            "entry": [
                {
                    "id": account.external_account_id,
                    "time": wm_ms,
                    "messaging": [
                        {
                            "sender": {"id": "psid-edge-1"},
                            "recipient": {"id": account.external_account_id},
                            "read": {"watermark": wm_ms},
                        }
                    ],
                }
            ],
        },
    )
    process_webhook(delivery=d_read)
    out_before.refresh_from_db()
    out_after.refresh_from_db()
    assert out_before.state == Message.State.READ
    assert out_after.state == Message.State.SENT

    # 3. NUL byte in one message does not roll back a valid sibling message.
    d_nul = WebhookDelivery.objects.create(
        provider=WebhookDelivery.Source.META_MESSENGER,
        dedupe_key=f"msgr-nul-{uuid.uuid4().hex}",
        payload={
            "object": "page",
            "entry": [
                {
                    "id": account.external_account_id,
                    "time": wm_ms,
                    "messaging": [
                        {
                            "sender": {"id": "psid-edge-1"},
                            "recipient": {"id": account.external_account_id},
                            "timestamp": wm_ms,
                            "message": {"mid": "m_nul_1", "text": "Ola\x00mundo"},
                        },
                        {
                            "sender": {"id": "psid-edge-1"},
                            "recipient": {"id": account.external_account_id},
                            "timestamp": wm_ms + 1000,
                            "message": {"mid": "m_ok_sibling", "text": "Mensagem normal"},
                        },
                    ],
                }
            ],
        },
    )
    process_webhook(delivery=d_nul)
    assert Message.objects.get(provider_message_id="m_nul_1").body == "Olamundo"
    assert Message.objects.get(provider_message_id="m_ok_sibling").body == "Mensagem normal"


def test_instagram_send_uses_me_endpoint_when_page_id_unset(monkeypatch):
    seen_paths: list[str] = []

    def fake_exchange(host, method, path, headers, body):
        seen_paths.append(path)
        return 200, json.dumps({"message_id": "m_ig_me_1"}).encode()

    monkeypatch.setattr(meta_client, "_exchange", fake_exchange)
    client = meta_client.MetaMessaging(
        access_token="sys-token",
        page_access_token="page-token",
        page_id="",
        now=lambda: FROZEN_NOW,
    )
    sent = client.send_text(
        account_id="ig_account_123",
        recipient_id="igsid_999",
        body="Ola IG",
        request_key=uuid.uuid4(),
        last_inbound_at=FROZEN_NOW,
        provider="INSTAGRAM",
    )
    assert sent.provider_message_id == "m_ig_me_1"
    assert seen_paths == ["/v22.0/me/messages"]


def test_bearer_token_with_newline_fails_before_network_without_leaking(monkeypatch):
    calls: list[tuple] = []
    monkeypatch.setattr(meta_client, "_exchange", lambda *a, **kw: calls.append(a))
    provider = meta_client.MetaMessaging(
        access_token="secret-line1\r\nX-Injected: bad", now=lambda: FROZEN_NOW
    )
    with pytest.raises(meta_client.MetaNotConfigured) as exc:
        provider.send_text(
            account_id="999888777",
            recipient_id="351910000001",
            body="Bom dia",
            request_key=uuid.uuid4(),
            last_inbound_at=FROZEN_NOW,
        )
    assert exc.value.code == "meta_not_configured"
    assert "secret-line1" not in str(exc.value)
    assert calls == []


@pytest.mark.django_db
def test_long_provider_message_id_status_reconciliation_and_replay():
    account = ChannelAccount.objects.create(
        provider=Provider.WHATSAPP,
        external_account_id="999888797",
        label="WhatsApp Long ID",
    )
    identity = ChannelIdentity.objects.create(
        channel_account=account, external_identity_id="351910000097"
    )
    conversation = Conversation.objects.create(
        channel_identity=identity, last_inbound_at=FROZEN_NOW
    )
    long_id = "wamid." + "a" * 194  # 200-char accepted ID
    msg = Message.objects.create(
        conversation=conversation,
        channel_account=account,
        direction=Message.Direction.OUTBOUND,
        body="Teste",
        state=Message.State.SENT,
        provider_message_id=long_id,
        client_request_key=uuid.uuid4(),
    )
    delivery = WebhookDelivery.objects.create(
        provider=WebhookDelivery.Source.META_WHATSAPP,
        dedupe_key=f"long-{uuid.uuid4().hex}",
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
                                        "id": long_id,
                                        "status": "delivered",
                                        "timestamp": "1790247605",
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
    msg.refresh_from_db()
    assert msg.state == Message.State.DELIVERED
    process_webhook(delivery=delivery)
    assert MessageEvent.objects.filter(provider_message_id=long_id).count() == 1
