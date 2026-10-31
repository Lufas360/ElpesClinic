"""Explicit backend-to-Google reconciliation remains idempotent and selective."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from apps.integrations import providers
from apps.integrations.calendar import CalendarEvent, EventDraft, FakeCalendar
from apps.integrations.errors import ProviderUnavailable
from apps.scheduling.models import Appointment, Calendar

pytestmark = pytest.mark.django_db
PATH = "/api/v1/appointments/{}/reconciliation/export"
START = datetime(2026, 9, 24, 9, tzinfo=UTC)


def row(calendar, contact, staff, **overrides):
    return Appointment.objects.create(
        calendar=calendar,
        contact=contact,
        created_by=staff,
        starts_at=START,
        ends_at=START + timedelta(minutes=30),
        client_request_key=uuid.uuid4(),
        **overrides,
    )


def export(client, appointment, target):
    return client.post(
        PATH.format(appointment.id),
        {"version": appointment.version, "target_calendar": str(target.id)},
        content_type="application/json",
    )


def test_export_historical_record_once_to_selected_active_calendar(
    staff_client, staff, contact, monkeypatch
):
    old = Calendar.objects.create(google_calendar_id="old-test", label="Antigo", is_active=False)
    active = Calendar.objects.create(google_calendar_id="clinic-test", label="Clínica")
    appointment = row(old, contact, staff, google_event_id="dev-fake", sync_state="SYNCED")
    provider = FakeCalendar()
    monkeypatch.setattr(providers, "calendar", lambda: provider)

    first = export(staff_client, appointment, active)
    second = export(staff_client, appointment, active)

    assert first.status_code == 200
    assert second.status_code == 200
    appointment.refresh_from_db()
    assert appointment.calendar_id == active.id
    assert appointment.google_event_id in provider.events["clinic-test"]
    assert appointment.sync_state == "SYNCED"
    assert len(provider.events["clinic-test"]) == 1
    assert "old-test" not in provider.events


def test_export_refuses_cancelled_stale_and_unverified_records(
    staff_client, staff, contact, monkeypatch
):
    active = Calendar.objects.create(google_calendar_id="clinic-test", label="Clínica")
    cancelled = row(active, contact, staff, state="CANCELLED")
    provider = FakeCalendar()
    monkeypatch.setattr(providers, "calendar", lambda: provider)

    assert export(staff_client, cancelled, active).status_code == 400
    cancelled.state = "CONFIRMED"
    cancelled.save(update_fields=["state"])
    stale = staff_client.post(
        PATH.format(cancelled.id),
        {"version": cancelled.version + 1, "target_calendar": str(active.id)},
        content_type="application/json",
    )
    assert stale.status_code == 409
    monkeypatch.setattr(
        provider, "list_events", lambda **kwargs: (_ for _ in ()).throw(ProviderUnavailable())
    )
    assert export(staff_client, cancelled, active).status_code != 200
    assert not provider.events.get("clinic-test")


def test_export_recovers_after_uncertain_provider_response(
    staff_client, staff, contact, monkeypatch
):
    active = Calendar.objects.create(google_calendar_id="clinic-test", label="Clínica")
    appointment = row(active, contact, staff)
    provider = FakeCalendar()
    monkeypatch.setattr(providers, "calendar", lambda: provider)
    original = provider.create_event

    def uncertain(**kwargs):
        original(**kwargs)
        raise ProviderUnavailable()

    monkeypatch.setattr(provider, "create_event", uncertain)
    assert export(staff_client, appointment, active).status_code != 200
    appointment.refresh_from_db()
    assert appointment.google_event_id is None
    monkeypatch.setattr(provider, "create_event", original)

    recovered = export(staff_client, appointment, active)
    assert recovered.status_code == 200
    assert len(provider.events["clinic-test"]) == 1


def test_uncertain_export_cannot_switch_target_calendar(staff_client, staff, contact, monkeypatch):
    historical = Calendar.objects.create(
        google_calendar_id="historical-test", label="Histórico", is_active=False
    )
    first_target = Calendar.objects.create(google_calendar_id="first-test", label="Primeiro")
    other_target = Calendar.objects.create(google_calendar_id="other-test", label="Outro")
    appointment = row(historical, contact, staff)
    provider = FakeCalendar()
    monkeypatch.setattr(providers, "calendar", lambda: provider)
    original = provider.create_event

    def uncertain(**kwargs):
        original(**kwargs)
        raise ProviderUnavailable()

    monkeypatch.setattr(provider, "create_event", uncertain)
    assert export(staff_client, appointment, first_target).status_code != 200
    appointment.refresh_from_db()
    assert appointment.pending_change["target_calendar"] == str(first_target.id)
    assert export(staff_client, appointment, other_target).status_code == 409
    assert "other-test" not in provider.events

    monkeypatch.setattr(provider, "create_event", original)
    assert export(staff_client, appointment, first_target).status_code == 200
    assert len(provider.events["first-test"]) == 1


def test_definite_busy_conflict_releases_export_target(staff_client, staff, contact, monkeypatch):
    historical = Calendar.objects.create(
        google_calendar_id="historical-test", label="Histórico", is_active=False
    )
    busy_target = Calendar.objects.create(google_calendar_id="busy-test", label="Ocupado")
    free_target = Calendar.objects.create(google_calendar_id="free-test", label="Livre")
    appointment = row(historical, contact, staff)
    provider = FakeCalendar()
    provider.create_event(
        calendar_id="busy-test",
        request_key=uuid.uuid4(),
        draft=EventDraft(title="Outro", starts_at=START, ends_at=START + timedelta(minutes=30)),
    )
    monkeypatch.setattr(providers, "calendar", lambda: provider)

    assert export(staff_client, appointment, busy_target).status_code == 409
    appointment.refresh_from_db()
    assert appointment.pending_change is None
    assert export(staff_client, appointment, free_target).status_code == 200


def test_moved_linked_event_does_not_strand_fresh_export(staff_client, staff, contact, monkeypatch):
    active = Calendar.objects.create(google_calendar_id="clinic-test", label="Clínica")
    appointment = row(active, contact, staff, google_event_id="moved-test", sync_state="SYNCED")
    provider = FakeCalendar()
    provider.restore_event(
        calendar_id="clinic-test",
        request_key=appointment.client_request_key,
        event=CalendarEvent(
            event_id="moved-test",
            etag="moved-etag",
            title="Consulta",
            starts_at=START + timedelta(hours=1),
            ends_at=START + timedelta(hours=1, minutes=30),
        ),
    )
    monkeypatch.setattr(providers, "calendar", lambda: provider)

    assert export(staff_client, appointment, active).status_code == 409
    appointment.refresh_from_db()
    assert appointment.pending_change is None
