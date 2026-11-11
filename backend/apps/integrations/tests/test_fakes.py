import hashlib
import hmac
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from apps.integrations import providers
from apps.integrations.calendar import EventDraft, FakeCalendar
from apps.integrations.errors import ProviderConflict, ProviderNotFound, ProviderRejected
from apps.integrations.meta import (
    CampaignInsight,
    FakeAds,
    FakeLeads,
    FakeMessaging,
    InboundMessage,
    StatusUpdate,
    parse_whatsapp,
    verify_signature,
)

NOW = datetime(2026, 9, 24, 9, 0, tzinfo=UTC)
DRAFT = EventDraft(title="Consulta", starts_at=NOW, ends_at=NOW + timedelta(minutes=30))


def test_creating_an_event_twice_with_one_key_returns_the_same_event():
    calendar, key = FakeCalendar(), uuid.uuid4()

    first = calendar.create_event(calendar_id="c", request_key=key, draft=DRAFT)
    second = calendar.create_event(calendar_id="c", request_key=key, draft=DRAFT)

    assert first == second
    assert calendar.list_events(calendar_id="c", start=NOW, end=NOW + timedelta(hours=1)) == [first]


def test_updates_with_a_stale_etag_conflict_instead_of_overwriting():
    calendar = FakeCalendar()
    event = calendar.create_event(calendar_id="c", request_key=uuid.uuid4(), draft=DRAFT)
    calendar.update_event(calendar_id="c", event_id=event.event_id, etag=event.etag, draft=DRAFT)

    with pytest.raises(ProviderConflict):
        calendar.update_event(
            calendar_id="c", event_id=event.event_id, etag=event.etag, draft=DRAFT
        )
    with pytest.raises(ProviderNotFound):
        calendar.cancel_event(calendar_id="c", event_id="missing", etag="x")


def test_cancelled_events_leave_the_agenda():
    calendar = FakeCalendar()
    event = calendar.create_event(calendar_id="c", request_key=uuid.uuid4(), draft=DRAFT)
    calendar.cancel_event(calendar_id="c", event_id=event.event_id, etag=event.etag)

    assert calendar.list_events(calendar_id="c", start=NOW, end=NOW + timedelta(hours=1)) == []


def test_free_text_outside_the_24_hour_window_is_rejected():
    messaging = FakeMessaging(now=lambda: NOW)
    send = {"account_id": "a", "recipient_id": "r", "body": "Olá"}

    with pytest.raises(ProviderRejected):
        messaging.send_text(request_key=uuid.uuid4(), last_inbound_at=None, **send)
    with pytest.raises(ProviderRejected):
        messaging.send_text(
            request_key=uuid.uuid4(), last_inbound_at=NOW - timedelta(hours=25), **send
        )
    sent = messaging.send_text(
        request_key=uuid.uuid4(), last_inbound_at=NOW - timedelta(hours=1), **send
    )
    assert sent.provider_message_id.startswith("fake.")


def test_retrying_a_sent_text_returns_the_original_even_after_the_window_closes():
    clock = {"now": NOW}
    messaging, key = FakeMessaging(now=lambda: clock["now"]), uuid.uuid4()
    send = {"account_id": "a", "recipient_id": "r", "body": "Olá", "request_key": key}

    first = messaging.send_text(last_inbound_at=NOW - timedelta(hours=1), **send)
    clock["now"] = NOW + timedelta(hours=30)

    assert messaging.send_text(last_inbound_at=NOW - timedelta(hours=1), **send) == first
    assert len(messaging.outbox) == 1


def test_sends_are_idempotent_per_request_key():
    messaging, key = FakeMessaging(now=lambda: NOW), uuid.uuid4()
    template = {
        "account_id": "a",
        "recipient_id": "r",
        "template_name": "confirmacao",
        "language": "pt_PT",
        "parameters": [],
        "request_key": key,
    }

    assert messaging.send_template(**template) == messaging.send_template(**template)
    assert len(messaging.outbox) == 1


def whatsapp(value: dict) -> dict:
    """A WhatsApp Cloud API webhook with fictional IDs."""
    value = {"messaging_product": "whatsapp", "metadata": {"phone_number_id": "pn1"}, **value}
    return {
        "object": "whatsapp_business_account",
        "entry": [{"id": "waba1", "changes": [{"field": "messages", "value": value}]}],
    }


STAMP = str(int(NOW.timestamp()))


def test_whatsapp_text_and_status_events_are_normalized():
    payload = whatsapp(
        {
            "contacts": [{"wa_id": "351900000001", "profile": {"name": "Rui Teste"}}],
            "messages": [
                {
                    "from": "351900000001",
                    "id": "wamid.1",
                    "timestamp": STAMP,
                    "type": "text",
                    "text": {"body": "Olá"},
                }
            ],
            "statuses": [
                {
                    "id": "wamid.0",
                    "status": "failed",
                    "timestamp": STAMP,
                    "errors": [{"code": 131047, "title": "Re-engagement message"}],
                },
                {"id": "wamid.0", "status": "deleted", "timestamp": STAMP},
            ],
        }
    )

    assert FakeMessaging().parse_webhook(payload) == [
        InboundMessage(
            account_id="pn1",
            sender_id="351900000001",
            provider_message_id="wamid.1",
            sent_at=NOW,
            kind="TEXT",
            body="Olá",
            sender_name="Rui Teste",
        ),
        StatusUpdate("pn1", "wamid.0", "FAILED", NOW, error_code="131047"),
    ]


@pytest.mark.parametrize(
    ("item", "kind", "body"),
    [
        (
            {
                "type": "image",
                "image": {"id": "md1", "mime_type": "image/jpeg", "caption": "Raio-X"},
            },
            "MEDIA",
            "Raio-X",
        ),
        ({"type": "button", "button": {"text": "Confirmo"}}, "INTERACTIVE_REPLY", "Confirmo"),
        (
            {"type": "interactive", "interactive": {"button_reply": {"id": "b", "title": "Sim"}}},
            "INTERACTIVE_REPLY",
            "Sim",
        ),
        ({"type": "location", "location": {"latitude": 38.7}}, "UNSUPPORTED", ""),
    ],
)
def test_whatsapp_message_types(item, kind, body):
    payload = whatsapp(
        {"messages": [{"from": "351900000001", "id": "wamid.2", "timestamp": STAMP, **item}]}
    )

    [message] = parse_whatsapp(payload)

    assert (message.kind, message.body) == (kind, body)
    assert message.media == (
        {"type": "image", "id": "md1", "mime_type": "image/jpeg"} if kind == "MEDIA" else None
    )


def test_non_whatsapp_payloads_and_other_fields_are_skipped():
    echo = whatsapp({"messages": [{"from": "x", "id": "y", "timestamp": STAMP, "type": "text"}]})
    echo["entry"][0]["changes"][0]["field"] = "smb_message_echoes"

    assert parse_whatsapp({"object": "instagram", "entry": []}) == []
    assert parse_whatsapp(echo) == []
    odd = whatsapp({})
    odd["entry"][0]["changes"] = [
        "x",
        {"field": "messages", "value": "y"},
        {"field": "messages", "value": {"metadata": "z"}},
    ]
    assert parse_whatsapp(odd) == []


def test_unknown_meta_lead_is_not_found():
    with pytest.raises(ProviderNotFound):
        FakeLeads().fetch_lead(leadgen_id="nope")


def test_meta_signature_check():
    body = b'{"entry": []}'
    good = "sha256=" + hmac.new(b"segredo", body, hashlib.sha256).hexdigest()

    assert verify_signature(body=body, header=good, app_secret="segredo")
    assert not verify_signature(body=body + b" ", header=good, app_secret="segredo")
    assert not verify_signature(body=body, header=None, app_secret="segredo")
    assert not verify_signature(body=body, header=good, app_secret="")
    assert not verify_signature(body=body, header="sha256=ção", app_secret="segredo")


def test_registry_gives_fakes_in_tests_and_refuses_unbuilt_live_clients(settings):
    providers.reset()
    assert isinstance(providers.calendar(), FakeCalendar)
    assert providers.calendar() is providers.calendar()

    settings.INTEGRATIONS = "live"
    providers.reset()
    with pytest.raises(NotImplementedError):
        providers.messaging()
    providers.reset()


def test_sync_returns_only_changes_since_the_token():
    calendar = FakeCalendar()
    first = calendar.create_event(calendar_id="c", request_key=uuid.uuid4(), draft=DRAFT)
    page = calendar.sync_events(calendar_id="c", sync_token=None)
    assert page.events == [first]

    assert calendar.sync_events(calendar_id="c", sync_token=page.next_sync_token).events == []
    moved = calendar.update_event(
        calendar_id="c", event_id=first.event_id, etag=first.etag, draft=DRAFT
    )
    assert calendar.sync_events(calendar_id="c", sync_token=page.next_sync_token).events == [moved]


def test_fake_ads_adds_up_only_the_days_in_the_requested_range():
    ads, day1, day2 = FakeAds(), NOW.date(), NOW.date() + timedelta(days=1)
    ads.add_day(day=day1, insight=CampaignInsight("cmp-1", spend_cents=1000, reach=90, clicks=4))
    ads.add_day(day=day2, insight=CampaignInsight("cmp-1", spend_cents=500, reach=60, clicks=1))

    first_day = ads.campaign_insights(campaign_ids=["cmp-1", "cmp-2"], start=day1, end=day1)
    both_days = ads.campaign_insights(campaign_ids=["cmp-1"], start=day1, end=day2)

    assert first_day == [CampaignInsight("cmp-1", 1000, 90, 4)]
    assert both_days == [CampaignInsight("cmp-1", 1500, 150, 5)]


def test_a_request_key_is_scoped_to_its_calendar():
    calendar, key = FakeCalendar(), uuid.uuid4()

    first = calendar.create_event(calendar_id="a", request_key=key, draft=DRAFT)
    second = calendar.create_event(calendar_id="b", request_key=key, draft=DRAFT)

    calendar.cancel_event(calendar_id="a", event_id=first.event_id, etag=first.etag)

    assert calendar.get_event(calendar_id="a", event_id=first.event_id).cancelled
    assert not calendar.get_event(calendar_id="b", event_id=second.event_id).cancelled


def test_restored_etags_cannot_be_reused_after_restart():
    from dataclasses import replace

    from apps.integrations.errors import ProviderConflict

    calendar = FakeCalendar()
    event = calendar.create_event(calendar_id="restore-test", request_key=uuid.uuid4(), draft=DRAFT)
    restored = FakeCalendar()
    event = replace(event, etag="etag-2")
    restored.restore_event(calendar_id="restore-test", request_key=uuid.uuid4(), event=event)
    updated = restored.update_event(
        calendar_id="restore-test", event_id=event.event_id, etag=event.etag, draft=DRAFT
    )
    assert updated.etag != event.etag
    with pytest.raises(ProviderConflict):
        restored.update_event(
            calendar_id="restore-test", event_id=event.event_id, etag=event.etag, draft=DRAFT
        )
