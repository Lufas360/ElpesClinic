import uuid
from datetime import UTC, datetime

import pytest

from apps.integrations import providers
from apps.integrations.calendar import EventDraft, FakeCalendar
from apps.integrations.errors import ProviderUnavailable
from apps.scheduling import services
from apps.scheduling.models import Appointment, NotificationJob

pytestmark = pytest.mark.django_db
START = datetime(2026, 9, 26, 9, tzinfo=UTC)
END = datetime(2026, 9, 26, 9, 30, tzinfo=UTC)


@pytest.fixture
def booked(contact, staff, monkeypatch):
    from apps.scheduling.models import Calendar

    provider = FakeCalendar()
    monkeypatch.setattr(providers, "calendar", lambda: provider)
    calendar = Calendar.objects.create(google_calendar_id="changes-test", label="Clínica Teste")
    row = services.book_appointment(
        contact_id=contact.id,
        calendar_id=calendar.id,
        starts_at=datetime(2026, 9, 25, 9, tzinfo=UTC),
        ends_at=datetime(2026, 9, 25, 9, 30, tzinfo=UTC),
        client_request_key=uuid.uuid4(),
        actor=staff,
    )
    return row, provider


def change(client, row, action, **overrides):
    body = {"version": 1}
    if action == "reschedule":
        body.update(starts_at=START.isoformat(), ends_at=END.isoformat())
    else:
        body["reason"] = "Pedido do contacto de teste"
    return client.post(
        f"/api/v1/appointments/{row.id}/{action}",
        {**body, **overrides},
        content_type="application/json",
    )


def remote(row, provider):
    return provider.events[row.calendar.google_calendar_id][row.google_event_id]


@pytest.mark.parametrize("action", ["reschedule", "cancel"])
def test_changes_confirm_provider_version_history_and_supersede_jobs(staff_client, booked, action):
    row, provider = booked
    event_id = row.google_event_id
    original = (row.starts_at, row.ends_at)
    job = NotificationJob.objects.create(
        appointment=row, appointment_version=1, kind="CONFIRMATION", due_at=row.starts_at
    )
    stage = row.contact.journey_card.stage
    response = change(staff_client, row, action)
    assert response.status_code == 200
    row.refresh_from_db()
    job.refresh_from_db()
    event = remote(row, provider)
    assert row.google_event_id == event.event_id == event_id
    assert row.google_etag == event.etag and row.sync_state == "SYNCED"
    assert row.version == response.json()["version"] == 2
    assert (row.starts_at, row.ends_at) == (event.starts_at, event.ends_at)
    assert (row.starts_at, row.ends_at) == ((START, END) if action == "reschedule" else original)
    assert row.state == ("CONFIRMED" if action == "reschedule" else "CANCELLED")
    assert event.cancelled == (action == "cancel")
    assert bool(row.cancelled_at) == (action == "cancel")
    history = row.history.get(appointment_version=2)
    assert history.event_type == ("RESCHEDULED" if action == "reschedule" else "CANCELLED")
    assert (history.starts_at, history.ends_at, history.state) == (
        row.starts_at,
        row.ends_at,
        row.state,
    )
    assert history.actor_id == row.created_by_id
    if action == "cancel":
        assert history.reason == "Pedido do contacto de teste"
    assert job.state in ("CANCELLED", "SUPERSEDED")
    row.contact.journey_card.refresh_from_db()
    assert row.contact.journey_card.stage == stage
    revision = provider.revision
    assert change(staff_client, row, action).status_code == 200
    assert row.history.count() == 2 and provider.revision == revision
    different = (
        {"starts_at": "2026-09-26T09:15:00Z"}
        if action == "reschedule"
        else {"reason": "Outro pedido"}
    )
    assert change(staff_client, row, action, **different).status_code == 409


@pytest.mark.parametrize("action", ["reschedule", "cancel"])
@pytest.mark.parametrize("state", ["CANCELLED", "ATTENDED", "NO_SHOW", "EXPIRED"])
def test_terminal_appointments_refuse_changes(staff_client, booked, action, state):
    row, provider = booked
    Appointment.objects.filter(id=row.id).update(state=state)
    before = remote(row, provider)
    assert change(staff_client, row, action).status_code in (400, 409)
    row.refresh_from_db()
    assert row.state == state and row.version == 1 and row.history.count() == 1
    assert remote(row, provider) == before


@pytest.mark.parametrize("action", ["reschedule", "cancel"])
def test_stale_version_refuses_provider_write(staff_client, booked, action):
    row, provider = booked
    Appointment.objects.filter(id=row.id).update(version=2)
    before = remote(row, provider)
    assert change(staff_client, row, action).status_code == 409
    assert remote(row, provider) == before
    row.refresh_from_db()
    assert row.version == 2 and row.history.count() == 1


@pytest.mark.parametrize("action", ["reschedule", "cancel"])
def test_remote_etag_conflict_does_not_overwrite_either_side(staff_client, booked, action):
    row, provider = booked
    original = (row.starts_at, row.ends_at)
    changed = provider.update_event(
        calendar_id=row.calendar.google_calendar_id,
        event_id=row.google_event_id,
        etag=row.google_etag,
        draft=EventDraft("Alteração externa de teste", START, END),
    )
    assert change(staff_client, row, action).status_code == 409
    row.refresh_from_db()
    assert (row.starts_at, row.ends_at) == original
    assert row.version == 1 and row.state == "CONFIRMED" and row.history.count() == 1
    assert remote(row, provider) == changed


@pytest.mark.parametrize("action", ["reschedule", "cancel"])
def test_timeout_after_provider_success_recovers_without_another_write(
    staff_client, booked, action, monkeypatch
):
    row, provider = booked
    method = "update_event" if action == "reschedule" else "cancel_event"
    original = getattr(provider, method)
    writes = []

    def timeout_after_write(**kwargs):
        writes.append(kwargs)
        original(**kwargs)
        raise ProviderUnavailable("timeout")

    monkeypatch.setattr(provider, method, timeout_after_write)
    assert change(staff_client, row, action).status_code in (202, 400, 502, 503)
    row.refresh_from_db()
    assert row.version == 1 and row.state == "CONFIRMED" and row.history.count() == 1
    get_event = provider.get_event
    reads = []

    def observe_read(**kwargs):
        reads.append(kwargs)
        return get_event(**kwargs)

    monkeypatch.setattr(provider, "get_event", observe_read)
    assert change(staff_client, row, action).status_code == 200
    row.refresh_from_db()
    assert reads and len(writes) == 1
    assert row.version == 2 and row.history.count() == 2 and row.sync_state == "SYNCED"
    assert row.google_etag == remote(row, provider).etag


@pytest.mark.parametrize("action", ["reschedule", "cancel"])
def test_failure_before_provider_write_preserves_local_state(
    staff_client, booked, action, monkeypatch
):
    row, provider = booked
    before = remote(row, provider)

    def fail(**kwargs):
        raise ProviderUnavailable("timeout")

    monkeypatch.setattr(
        provider, "update_event" if action == "reschedule" else "cancel_event", fail
    )
    assert change(staff_client, row, action).status_code in (202, 400, 502, 503)
    row.refresh_from_db()
    assert (row.starts_at, row.ends_at) == (before.starts_at, before.ends_at)
    assert row.state == "CONFIRMED" and row.version == 1 and row.history.count() == 1
    assert remote(row, provider) == before


def test_reschedule_refuses_busy_slot(staff_client, booked):
    row, provider = booked
    provider.create_event(
        calendar_id=row.calendar.google_calendar_id,
        request_key=uuid.uuid4(),
        draft=EventDraft("Ocupado de teste", START, END),
    )
    before = remote(row, provider)
    assert change(staff_client, row, "reschedule").status_code == 409
    row.refresh_from_db()
    assert row.version == 1 and row.history.count() == 1 and remote(row, provider) == before


@pytest.mark.parametrize("action", ["reschedule", "cancel"])
def test_local_finalization_failure_recovers_same_intent(staff_client, booked, action, monkeypatch):
    row, provider = booked
    original = services._history

    def fail(*args, **kwargs):
        raise RuntimeError("finalization interrupted")

    monkeypatch.setattr(services, "_history", fail)
    assert change(staff_client, row, action).status_code == 500
    row.refresh_from_db()
    assert row.pending_change and row.version == 1
    revision = provider.revision
    monkeypatch.setattr(services, "_history", original)
    assert change(staff_client, row, action).status_code == 200
    row.refresh_from_db()
    assert row.pending_change is None and row.version == 2
    assert row.history.count() == 2 and provider.revision == revision


def test_new_busy_slot_before_write_can_be_changed(staff_client, booked, monkeypatch):
    row, provider = booked
    get = provider.get_event
    inserted = False

    def introduce_conflict(**kwargs):
        nonlocal inserted
        if not inserted:
            inserted = True
            provider.create_event(
                calendar_id=row.calendar.google_calendar_id,
                request_key=uuid.uuid4(),
                draft=EventDraft("Ocupado de teste", START, END),
            )
        return get(**kwargs)

    monkeypatch.setattr(provider, "get_event", introduce_conflict)
    assert change(staff_client, row, "reschedule").status_code == 409
    row.refresh_from_db()
    assert row.pending_change is None
    assert (
        change(
            staff_client,
            row,
            "reschedule",
            starts_at="2026-09-27T09:00:00Z",
            ends_at="2026-09-27T09:30:00Z",
        ).status_code
        == 200
    )


@pytest.mark.parametrize("action", ["reschedule", "cancel"])
def test_same_intent_can_finish_between_durable_handoff(staff_client, booked, action, monkeypatch):
    row, provider = booked
    get = provider.get_event
    calls = 0

    def concurrent_result(**kwargs):
        nonlocal calls
        calls += 1
        if calls == 2:
            values = dict(
                calendar_id=row.calendar.google_calendar_id,
                event_id=row.google_event_id,
                etag=row.google_etag,
            )
            if action == "reschedule":
                provider.update_event(**values, draft=EventDraft("Consulta", START, END))
            else:
                provider.cancel_event(**values)
        return get(**kwargs)

    monkeypatch.setattr(provider, "get_event", concurrent_result)
    assert change(staff_client, row, action).status_code == 200
    row.refresh_from_db()
    assert row.version == 2 and row.sync_state == "SYNCED" and row.pending_change is None


def test_booking_replay_after_failed_change_does_not_recreate_history(
    staff_client, booked, monkeypatch
):
    row, provider = booked

    def fail(**kwargs):
        raise ProviderUnavailable()

    monkeypatch.setattr(provider, "update_event", fail)
    assert change(staff_client, row, "reschedule").status_code == 400
    response = staff_client.post(
        "/api/v1/appointments",
        {
            "contact": str(row.contact_id),
            "calendar": str(row.calendar_id),
            "client_request_key": str(row.client_request_key),
            "starts_at": row.starts_at.isoformat(),
            "ends_at": row.ends_at.isoformat(),
        },
        content_type="application/json",
    )
    assert response.status_code in (200, 201)
    assert response.json()["id"] == str(row.id)
    assert response.json()["sync_state"] != "SYNCED"
    assert row.history.count() == 1 and len(provider.events["changes-test"]) == 1
