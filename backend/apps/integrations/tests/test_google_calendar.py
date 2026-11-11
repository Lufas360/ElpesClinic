import json
import uuid
from datetime import UTC, datetime
from urllib.parse import parse_qs, urlsplit

import pytest

from apps.integrations.calendar import EventDraft
from apps.integrations.errors import ProviderConflict, ProviderError, ProviderUnavailable

START = datetime(2026, 9, 24, 9, tzinfo=UTC)
DRAFT = EventDraft("Consulta de teste", START, datetime(2026, 9, 24, 9, 30, tzinfo=UTC))
EVENT = {
    "id": "event-test",
    "etag": '"v1"',
    "summary": DRAFT.title,
    "start": {"dateTime": "2026-09-24T10:00:00+01:00"},
    "end": {"dateTime": "2026-09-24T10:30:00+01:00"},
}


def client(monkeypatch, responses):
    from apps.integrations import google_calendar

    calls = []
    queue = [(200, {"access_token": "fictional-access", "expires_in": 3600}), *responses]

    def exchange(host, method, path, headers, body):
        calls.append((host, method, path, headers, body))
        assert queue, "Unexpected provider request"
        return queue.pop(0)

    monkeypatch.setattr(google_calendar, "_exchange", exchange)
    return google_calendar.GoogleCalendar(
        client_id="fictional-id",
        client_secret="fictional-secret",
        refresh_token="fictional-refresh",
    ), calls


def test_live_calendar_requires_configuration_before_network(monkeypatch):
    from apps.integrations.google_calendar import GoogleCalendar

    with pytest.raises(ProviderError):
        GoogleCalendar(client_id="", client_secret="", refresh_token="").list_events(
            calendar_id="test", start=START, end=DRAFT.ends_at
        )


def test_paged_read_refreshes_token_once_and_normalizes_lisbon_instants(monkeypatch):
    provider, calls = client(
        monkeypatch,
        [
            (200, {"items": [EVENT], "nextPageToken": "next-page"}),
            (
                200,
                {
                    "items": [
                        {
                            **EVENT,
                            "id": "day-test",
                            "start": {"date": "2026-09-24"},
                            "end": {"date": "2026-09-25"},
                        }
                    ]
                },
            ),
        ],
    )
    events = provider.list_events(calendar_id="clinic/calendar", start=START, end=DRAFT.ends_at)
    assert len(events) == 2 and events[0].starts_at == START
    assert events[1].starts_at == datetime(2026, 9, 23, 23, tzinfo=UTC)
    assert calls[0][:2] == ("oauth2.googleapis.com", "POST")
    assert parse_qs(calls[0][4].decode())["grant_type"] == ["refresh_token"]
    assert "clinic%2Fcalendar" in calls[1][2]
    assert parse_qs(urlsplit(calls[2][2]).query)["pageToken"] == ["next-page"]
    assert calls[1][3]["Authorization"] == "Bearer fictional-access"


def test_expired_sync_token_restarts_full_sync_and_reads_deletion_tombstones(monkeypatch):
    provider, calls = client(
        monkeypatch,
        [
            (410, {}),
            (
                200,
                {
                    "items": [{"id": "deleted", "etag": '"v2"', "status": "cancelled"}],
                    "nextSyncToken": "fresh-token",
                },
            ),
        ],
    )
    page = provider.sync_events(calendar_id="test", sync_token="expired")
    assert page.next_sync_token == "fresh-token" and page.events[0].cancelled
    assert "syncToken=expired" in calls[1][2] and "syncToken" not in calls[2][2]


def test_create_retries_recover_same_deterministic_event(monkeypatch):
    key = uuid.uuid4()
    event = {**EVENT, "id": "elpes" + key.hex}
    provider, calls = client(monkeypatch, [(404, {}), (200, event), (200, event)])
    first = provider.create_event(calendar_id="test", request_key=key, draft=DRAFT)
    second = provider.create_event(calendar_id="test", request_key=key, draft=DRAFT)
    assert first == second and first.event_id == event["id"]
    writes = [call for call in calls if call[0] == "www.googleapis.com" and call[1] == "POST"]
    assert len(writes) == 1 and json.loads(writes[0][4])["id"] == event["id"]


def test_google_create_writes_booker_description_and_reschedule_preserves_it(monkeypatch):
    key = uuid.uuid4()
    event = {**EVENT, "id": "elpes" + key.hex}
    provider, calls = client(monkeypatch, [(404, {}), (200, event), (200, event)])
    attributed = EventDraft(
        DRAFT.title,
        DRAFT.starts_at,
        DRAFT.ends_at,
        description="Marcada por: booker@example.invalid",
    )

    provider.create_event(calendar_id="test", request_key=key, draft=attributed)
    provider.update_event(calendar_id="test", event_id=event["id"], etag=EVENT["etag"], draft=DRAFT)

    create_call = next(
        call for call in calls if call[1] == "POST" and call[0] == "www.googleapis.com"
    )
    create_body = json.loads(create_call[4])
    patch_body = json.loads(next(call for call in calls if call[1] == "PATCH")[4])
    assert create_body["description"] == "Marcada por: booker@example.invalid"
    assert "description" not in patch_body


@pytest.mark.parametrize("action", ["update", "cancel"])
def test_provider_writes_send_if_match_and_report_conflict(monkeypatch, action):
    responses = [(412, {})] if action == "update" else [(200, EVENT), (412, {})]
    provider, calls = client(monkeypatch, responses)
    with pytest.raises(ProviderConflict):
        if action == "update":
            provider.update_event(
                calendar_id="test", event_id=EVENT["id"], etag='"v1"', draft=DRAFT
            )
        else:
            provider.cancel_event(calendar_id="test", event_id=EVENT["id"], etag='"v1"')
    assert calls[-1][3]["If-Match"] == '"v1"'


def test_cancel_confirms_empty_delete_response(monkeypatch):
    provider, calls = client(monkeypatch, [(200, EVENT), (204, {})])
    result = provider.cancel_event(calendar_id="test", event_id=EVENT["id"], etag='"v1"')
    assert result.cancelled and result.event_id == EVENT["id"] and calls[-1][1] == "DELETE"


@pytest.mark.parametrize("status", [401, 403, 429, 500])
def test_live_errors_never_expose_provider_bodies(monkeypatch, status):
    provider, _ = client(monkeypatch, [(status, {"error": "private provider response"})])
    with pytest.raises(ProviderError) as error:
        provider.list_events(calendar_id="test", start=START, end=DRAFT.ends_at)
    assert "private provider response" not in str(error.value)
    if status in (429, 500):
        assert isinstance(error.value, ProviderUnavailable)


def test_transport_timeout_is_safe_and_connection_is_closed(monkeypatch):
    from apps.integrations import google_calendar

    closed = []

    class TimeoutConnection:
        def __init__(self, host, timeout):
            assert host == "www.googleapis.com" and timeout > 0

        def request(self, *args, **kwargs):
            raise TimeoutError("Private transport details")

        def close(self):
            closed.append(True)

    monkeypatch.setattr(google_calendar.http.client, "HTTPSConnection", TimeoutConnection)
    with pytest.raises(ProviderUnavailable) as error:
        google_calendar._exchange("www.googleapis.com", "GET", "/test", {}, None)
    assert closed == [True] and "Private transport" not in str(error.value)


@pytest.mark.parametrize("reason", ["rateLimitExceeded", "userRateLimitExceeded"])
def test_quota_403_is_retryable_without_reauthorization(monkeypatch, reason):
    provider, _ = client(monkeypatch, [(403, {"error": {"errors": [{"reason": reason}]}})])
    with pytest.raises(ProviderUnavailable):
        provider.list_events(calendar_id="test", start=START, end=DRAFT.ends_at)


def test_explicit_named_zone_without_offset_is_supported():
    from apps.integrations.google_calendar import GoogleCalendar

    data = {**EVENT, "start": {"dateTime": "2026-09-24T10:00:00", "timeZone": "Europe/Lisbon"}}
    assert GoogleCalendar._event(data).starts_at == START


def test_full_reset_marks_snapshot_for_missing_event_reconciliation(monkeypatch):
    provider, _ = client(monkeypatch, [(410, {}), (200, {"items": [], "nextSyncToken": "fresh"})])
    assert provider.sync_events(calendar_id="test", sync_token="expired").full_sync
