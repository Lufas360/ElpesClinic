import uuid
from datetime import UTC, datetime, timedelta

import pytest
import time_machine

from apps.integrations import providers
from apps.integrations.calendar import EventDraft, FakeCalendar
from apps.integrations.errors import ProviderUnavailable
from apps.journey import services as journey_services
from apps.journey.models import JourneyCard
from apps.scheduling import services
from apps.scheduling.models import Appointment, Calendar

pytestmark = pytest.mark.django_db
START = datetime(2026, 9, 25, 9, tzinfo=UTC)
ENDED = START + timedelta(hours=1)


@pytest.fixture
def booked(contact, staff, monkeypatch):
    provider = FakeCalendar()
    monkeypatch.setattr(providers, "calendar", lambda: provider)
    calendar = Calendar.objects.create(google_calendar_id="attendance-test", label="Clínica Teste")
    row = services.book_appointment(
        contact_id=contact.id,
        calendar_id=calendar.id,
        starts_at=START,
        ends_at=START + timedelta(minutes=30),
        client_request_key=uuid.uuid4(),
        actor=staff,
    )
    return row, provider


def attendance(client, row, attended=True, version=1, now=ENDED):
    with time_machine.travel(now, tick=False):
        return client.post(
            f"/api/v1/appointments/{row.id}/attendance",
            {"version": version, "attended": attended},
            content_type="application/json",
        )


@pytest.mark.parametrize(
    "attended,state,stage",
    [
        (True, "ATTENDED", "REALIZADA"),
        (False, "NO_SHOW", "FALTOU"),
    ],
)
def test_staff_attendance_records_versions_history_and_first_consultation_stage(
    staff_client,
    booked,
    attended,
    state,
    stage,
):
    row, provider = booked
    card = row.contact.journey_card
    card_version, stage_count = card.version, card.history.count()
    revision = provider.revision
    response = attendance(staff_client, row, attended)
    assert response.status_code == 200
    row.refresh_from_db()
    card.refresh_from_db()
    assert row.state == response.json()["state"] == state and row.version == 2
    history = row.history.get(appointment_version=2)
    assert (history.event_type, history.state, history.actor_id) == (
        "ATTENDANCE_RECORDED",
        state,
        row.created_by_id,
    )
    assert (history.starts_at, history.ends_at) == (row.starts_at, row.ends_at)
    assert card.stage == stage and card.version == card_version + 1
    transition = card.history.get(card_version=card.version)
    assert (transition.from_stage, transition.to_stage, transition.source) == (
        "PRIMEIRA_CONSULTA_MARCADA",
        stage,
        "ATTENDANCE",
    )
    assert transition.appointment_id == row.id
    assert attendance(staff_client, row, attended).status_code == 200
    assert attendance(staff_client, row, attended, version=2).status_code == 200
    assert row.history.count() == 2 and card.history.count() == stage_count + 1
    assert provider.revision == revision
    assert attendance(staff_client, row, not attended, version=2).status_code in (400, 409)


@pytest.mark.parametrize(
    "first,stage",
    [
        (False, "PRIMEIRA_CONSULTA_MARCADA"),
        (True, "DESISTIU"),
    ],
)
def test_attendance_does_not_move_followups_or_cards_in_another_stage(
    staff_client, booked, first, stage
):
    row, _ = booked
    Appointment.objects.filter(id=row.id).update(is_first_consultation=first)
    JourneyCard.objects.filter(contact_id=row.contact_id).update(stage=stage)
    card = JourneyCard.objects.get(contact_id=row.contact_id)
    count, version = card.history.count(), card.version
    assert attendance(staff_client, row).status_code == 200
    card.refresh_from_db()
    assert (card.stage, card.version, card.history.count()) == (stage, version, count)


@pytest.mark.parametrize(
    "values,now",
    [
        ({}, START - timedelta(minutes=1)),
        ({"state": "CANCELLED"}, ENDED),
        ({"pending_change": {"action": "RESCHEDULED"}}, ENDED),
    ],
)
def test_invalid_attendance_preserves_appointment_and_stage(staff_client, booked, values, now):
    row, _ = booked
    Appointment.objects.filter(id=row.id).update(**values)
    card = row.contact.journey_card
    count = card.history.count()
    assert attendance(staff_client, row, now=now).status_code in (400, 409)
    row.refresh_from_db()
    card.refresh_from_db()
    assert row.version == 1 and row.history.count() == 1
    assert row.state == values.get("state", "CONFIRMED")
    assert card.stage == "PRIMEIRA_CONSULTA_MARCADA" and card.history.count() == count


def test_stale_attendance_is_a_conflict(staff_client, booked):
    row, _ = booked
    Appointment.objects.filter(id=row.id).update(version=2)
    assert attendance(staff_client, row, version=1).status_code == 409
    row.refresh_from_db()
    assert row.version == 2 and row.history.count() == 1


def test_attendance_and_journey_update_roll_back_together(staff_client, booked, monkeypatch):
    row, _ = booked

    def fail(**kwargs):
        raise RuntimeError("Interrupted stage transition")

    monkeypatch.setattr(journey_services, "apply_attendance", fail)
    assert attendance(staff_client, row).status_code == 500
    row.refresh_from_db()
    assert row.state == "CONFIRMED" and row.version == 1 and row.history.count() == 1


@pytest.mark.parametrize(
    "values,expected",
    [
        ({}, 1),
        ({"pending_change": {"action": "RESCHEDULED"}}, 0),
        ({"sync_state": "FAILED"}, 0),
        ({"state": "CANCELLED"}, 0),
    ],
)
def test_expiration_records_one_history_only_for_settled_confirmed_appointments(
    booked, values, expected
):
    row, _ = booked
    Appointment.objects.filter(id=row.id).update(**values)
    assert services.expire_past_appointments(now=START) == 0
    assert services.expire_past_appointments(now=ENDED) == expected
    assert services.expire_past_appointments(now=ENDED) == 0
    row.refresh_from_db()
    assert row.state == ("EXPIRED" if expected else values.get("state", "CONFIRMED"))
    assert row.version == 1 + expected and row.history.count() == 1 + expected
    if expected:
        assert row.history.get(appointment_version=2).event_type == "EXPIRED"
    assert row.contact.journey_card.stage == "PRIMEIRA_CONSULTA_MARCADA"


@pytest.mark.parametrize("change", ["rename", "move", "delete"])
def test_sync_tracks_stable_ids_and_records_external_changes_once(booked, change):
    row, provider = booked
    identity = {
        "calendar_id": row.calendar.google_calendar_id,
        "event_id": row.google_event_id,
        "etag": row.google_etag,
    }
    if change == "delete":
        remote = provider.cancel_event(**identity)
    else:
        start = START + timedelta(days=1) if change == "move" else START
        remote = provider.update_event(
            **identity,
            draft=EventDraft(
                "Consulta renomeada de teste",
                start,
                start + timedelta(minutes=30),
            ),
        )
    provider.create_event(
        calendar_id=identity["calendar_id"],
        request_key=uuid.uuid4(),
        draft=EventDraft("Evento externo de teste", START, ENDED),
    )
    for _ in range(2):
        services.sync_calendar(calendar_id=row.calendar_id)
        row.refresh_from_db()
        assert row.google_event_id == remote.event_id and row.google_etag == remote.etag
        assert row.version == 2 and row.history.count() == 2
        assert row.state == ("CANCELLED" if change == "delete" else "CONFIRMED")
        assert bool(row.cancelled_at) == (change == "delete")
        assert (row.starts_at, row.ends_at) == (remote.starts_at, remote.ends_at)
        history = row.history.get(appointment_version=2)
        assert history.event_type == "UPDATED_FROM_GOOGLE" and history.state == row.state
        assert history.actor_id is None and Appointment.objects.count() == 1
        assert row.contact.journey_card.stage == "PRIMEIRA_CONSULTA_MARCADA"
    row.calendar.refresh_from_db()
    assert row.calendar.sync_token and row.calendar.last_synced_at


def test_sync_preserves_pending_change_recovery(booked):
    row, provider = booked
    pending = {"action": "CANCELLED", "version": 1, "reason": "Pedido de teste"}
    Appointment.objects.filter(id=row.id).update(pending_change=pending, sync_state="FAILED")
    provider.cancel_event(
        calendar_id=row.calendar.google_calendar_id,
        event_id=row.google_event_id,
        etag=row.google_etag,
    )
    services.sync_calendar(calendar_id=row.calendar_id)
    row.refresh_from_db()
    assert row.pending_change == pending and row.sync_state == "FAILED"
    assert row.state == "CONFIRMED" and row.version == 1 and row.history.count() == 1


def test_sync_endpoint_uses_active_calendars_and_surfaces_provider_failure(
    staff_client, booked, monkeypatch
):
    row, provider = booked
    Calendar.objects.create(google_calendar_id="inactive-test", label="Antigo", is_active=False)
    calls, original = [], provider.sync_events

    def observe(**kwargs):
        calls.append(kwargs["calendar_id"])
        return original(**kwargs)

    monkeypatch.setattr(provider, "sync_events", observe)
    response = staff_client.post("/api/v1/calendars/sync")
    assert response.status_code == 200 and response.json() == {"synced": 1}
    assert calls == [row.calendar.google_calendar_id]

    def fail(**kwargs):
        raise ProviderUnavailable("Unavailable test provider")

    monkeypatch.setattr(provider, "sync_events", fail)
    response = staff_client.post("/api/v1/calendars/sync")
    assert response.status_code in (400, 502, 503)
    assert response.json()["error"]["code"] == "provider_unavailable"


def test_attendance_and_sync_require_staff(client, booked):
    row, _ = booked
    assert attendance(client, row).status_code == 401
    assert client.post("/api/v1/calendars/sync").status_code == 401


def test_rebooked_cancelled_first_consultation_still_advances_journey(staff_client, staff, booked):
    row, _ = booked
    services.cancel_appointment(appointment=row, expected_version=1, actor=staff)
    replacement = services.book_appointment(
        contact_id=row.contact_id,
        calendar_id=row.calendar_id,
        starts_at=START,
        ends_at=row.ends_at,
        actor=staff,
        client_request_key=uuid.uuid4(),
    )
    assert replacement.is_first_consultation
    assert attendance(staff_client, replacement).status_code == 200
    row.contact.journey_card.refresh_from_db()
    assert row.contact.journey_card.stage == "REALIZADA"


def test_expired_booking_moved_to_future_becomes_actionable_again(booked, staff):
    row, provider = booked
    assert services.expire_past_appointments(now=ENDED) == 1
    provider.update_event(
        calendar_id=row.calendar.google_calendar_id,
        event_id=row.google_event_id,
        etag=row.google_etag,
        draft=EventDraft(
            "Consulta reagendada", START + timedelta(days=2), ENDED + timedelta(days=2)
        ),
    )
    services.sync_calendar(calendar_id=row.calendar_id)
    row.refresh_from_db()
    assert row.state == "CONFIRMED" and row.sync_state == "SYNCED"
    services.cancel_appointment(appointment=row, expected_version=row.version, actor=staff)


def test_full_reset_reconciles_deleted_event_missing_from_snapshot(booked, monkeypatch):
    from apps.integrations.calendar import EventPage
    from apps.integrations.errors import ProviderNotFound

    row, provider = booked
    monkeypatch.setattr(
        provider, "sync_events", lambda **kwargs: EventPage([], "fresh", full_sync=True)
    )

    def missing(**kwargs):
        raise ProviderNotFound()

    monkeypatch.setattr(provider, "get_event", missing)
    services.sync_calendar(calendar_id=row.calendar_id)
    row.refresh_from_db()
    assert row.state == "CANCELLED" and row.version == 2
    services.sync_calendar(calendar_id=row.calendar_id)
    row.refresh_from_db()
    assert row.version == 2 and row.history.count() == 2
