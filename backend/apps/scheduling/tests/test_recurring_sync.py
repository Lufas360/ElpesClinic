"""Imported recurring occurrences must follow master-only incremental Google changes."""

import uuid
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from apps.core.errors import DomainError
from apps.integrations import providers
from apps.integrations.calendar import CalendarEvent, EventPage, FakeCalendar
from apps.integrations.errors import ProviderUnavailable
from apps.scheduling import services
from apps.scheduling.models import Calendar

pytestmark = pytest.mark.django_db
START = datetime(2026, 9, 25, 9, tzinfo=UTC)


@pytest.fixture
def imported_occurrence(contact, staff, monkeypatch):
    provider = FakeCalendar()
    monkeypatch.setattr(providers, "calendar", lambda: provider)
    calendar = Calendar.objects.create(
        google_calendar_id="fictional-recurring", label="Clínica Teste", sync_token="before"
    )
    occurrence = CalendarEvent(
        "series_20260925T090000Z",
        "instance-before",
        "Consulta",
        START,
        START + timedelta(minutes=30),
        recurring_event_id="series",
    )
    provider.restore_event(
        calendar_id=calendar.google_calendar_id, request_key=uuid.uuid4(), event=occurrence
    )
    row = services.import_google_event(
        calendar_id=calendar.id,
        google_event_id=occurrence.event_id,
        reviewed_etag=occurrence.etag,
        contact_id=contact.id,
        actor=staff,
    )
    master = replace(
        occurrence,
        event_id="series",
        etag="master-after",
        recurring_event_id="",
        is_recurring_series=True,
    )
    monkeypatch.setattr(
        provider, "sync_events", lambda **kwargs: EventPage([master], "after", full_sync=False)
    )
    return row, calendar, provider, occurrence


@pytest.mark.parametrize("change", ["move", "cancel", "delete"])
@pytest.mark.parametrize("legacy", [False, True])
def test_incremental_master_change_reconciles_imported_occurrence(
    imported_occurrence, change, legacy
):
    row, calendar, provider, occurrence = imported_occurrence
    if legacy:
        row.google_recurring_event_id = None
        row.save(update_fields=["google_recurring_event_id"])
    if change == "delete":
        del provider.events[calendar.google_calendar_id][occurrence.event_id]
    else:
        updated = replace(
            occurrence,
            etag="instance-after",
            cancelled=change == "cancel",
            starts_at=START + timedelta(hours=2),
            ends_at=START + timedelta(hours=2, minutes=30),
        )
        provider.restore_event(
            calendar_id=calendar.google_calendar_id, request_key=uuid.uuid4(), event=updated
        )

    assert services.sync_calendar(calendar_id=calendar.id) == 1
    row.refresh_from_db()
    calendar.refresh_from_db()
    assert calendar.sync_token == "after"
    assert row.version == 2 and row.sync_state == "SYNCED"
    if change == "move":
        assert row.starts_at == START + timedelta(hours=2)
        assert row.ends_at == START + timedelta(hours=2, minutes=30)
        assert row.state == "CONFIRMED"
    else:
        assert row.state == "CANCELLED"
    assert row.history.get(appointment_version=2).event_type == "UPDATED_FROM_GOOGLE"
    assert services.sync_calendar(calendar_id=calendar.id) == 0
    assert row.history.count() == 2


def test_ordinary_incremental_sync_does_not_reread_history(imported_occurrence, monkeypatch):
    row, calendar, provider, _ = imported_occurrence
    monkeypatch.setattr(provider, "sync_events", lambda **kwargs: EventPage([], "after"))

    def must_not_read(**kwargs):
        raise AssertionError("No series changed; historical bookings need no individual GET.")

    monkeypatch.setattr(provider, "get_event", must_not_read)
    assert services.sync_calendar(calendar_id=calendar.id) == 0
    row.refresh_from_db()
    assert row.version == 1 and row.history.count() == 1


def test_legacy_metadata_discovery_is_once_without_history(imported_occurrence, monkeypatch):
    row, calendar, provider, occurrence = imported_occurrence
    row.google_recurring_event_id = None
    row.save(update_fields=["google_recurring_event_id"])
    monkeypatch.setattr(
        provider, "get_event", lambda **kwargs: replace(occurrence, recurring_event_id="")
    )
    assert services.sync_calendar(calendar_id=calendar.id) == 0
    row.refresh_from_db()
    assert row.google_recurring_event_id == ""
    assert row.version == 1 and row.history.count() == 1

    def must_not_read(**kwargs):
        raise AssertionError("Verified one-off events are not affected by another series.")

    monkeypatch.setattr(provider, "get_event", must_not_read)
    assert services.sync_calendar(calendar_id=calendar.id) == 0


def test_deleted_master_tombstone_reconciles_known_occurrence(imported_occurrence, monkeypatch):
    row, calendar, provider, occurrence = imported_occurrence
    assert row.google_recurring_event_id == "series"
    monkeypatch.setattr(
        provider,
        "sync_events",
        lambda **kwargs: EventPage(
            [CalendarEvent("series", "deleted", "", None, None, cancelled=True)], "after"
        ),
    )
    provider.events[calendar.google_calendar_id][occurrence.event_id] = CalendarEvent(
        occurrence.event_id, "instance-deleted", "", None, None, cancelled=True
    )
    assert services.sync_calendar(calendar_id=calendar.id) == 1
    row.refresh_from_db()
    assert row.state == "CANCELLED"
    assert row.google_recurring_event_id == "series"


def test_unreadable_occurrence_does_not_consume_incremental_token(imported_occurrence, monkeypatch):
    row, calendar, provider, _ = imported_occurrence

    def unavailable(**kwargs):
        raise ProviderUnavailable()

    monkeypatch.setattr(provider, "get_event", unavailable)
    with pytest.raises(DomainError):
        services.sync_calendar(calendar_id=calendar.id)
    calendar.refresh_from_db()
    row.refresh_from_db()
    assert calendar.sync_token == "before"
    assert row.version == 1 and row.state == "CONFIRMED"


def test_pending_occurrence_defers_incremental_token_without_read(imported_occurrence, monkeypatch):
    row, calendar, provider, _ = imported_occurrence
    row.pending_change = {"action": "RESCHEDULED"}
    row.save(update_fields=["pending_change"])

    def must_not_read(**kwargs):
        raise AssertionError("Pending provider writes must reconcile through their retry.")

    monkeypatch.setattr(provider, "get_event", must_not_read)
    assert services.sync_calendar(calendar_id=calendar.id) == 0
    calendar.refresh_from_db()
    row.refresh_from_db()
    assert calendar.sync_token == "before"
    assert row.version == 1 and row.pending_change == {"action": "RESCHEDULED"}
