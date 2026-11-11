"""Staff-private inventory of selected personal Google events."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from django.contrib.auth import get_user_model
from django.test import Client

from apps.accounts.models import GoogleCalendarConnection, GoogleCalendarSelection
from apps.accounts.services import save_google_connection
from apps.integrations import providers
from apps.integrations.calendar import EventDraft, FakeCalendar
from apps.integrations.google_calendar import CalendarAuthorizationRequired
from apps.scheduling.models import Appointment, Calendar

pytestmark = pytest.mark.django_db
START = datetime(2026, 9, 24, 9, tzinfo=UTC)
RANGE = {"start": "2026-09-24T09:00:00Z", "end": "2026-09-24T11:00:00Z"}
PATH = "/api/v1/appointments/reconciliation/personal"


def connection_for(user, label):
    connection = save_google_connection(
        actor=user,
        google_subject=f"fictional-{label}",
        account_email=f"{label}@example.invalid",
        refresh_token=f"fictional-{label}-grant",
        scopes="calendar.events",
    )
    selection = GoogleCalendarSelection.objects.create(
        connection=connection, google_calendar_id="shared@example.invalid", label=label
    )
    return connection, selection


def test_inventory_offers_only_unlinked_personal_events(staff, staff_client, contact, monkeypatch):
    connection, selection = connection_for(staff, "Pessoal")
    provider = FakeCalendar()
    monkeypatch.setattr(providers, "calendar_for_connection", lambda row: provider)
    draft = EventDraft("Evento Teste", START, START + timedelta(minutes=30))
    linked = provider.create_event(
        calendar_id=selection.google_calendar_id, request_key=uuid.uuid4(), draft=draft
    )
    unlinked = provider.create_event(
        calendar_id=selection.google_calendar_id, request_key=uuid.uuid4(), draft=draft
    )
    Appointment.objects.create(
        personal_connection=connection,
        personal_google_calendar_id=selection.google_calendar_id,
        google_subject_at_booking=connection.google_subject,
        google_event_id=linked.event_id,
        google_etag=linked.etag,
        contact=contact,
        created_by=staff,
        starts_at=START,
        ends_at=START + timedelta(minutes=30),
        client_request_key=uuid.uuid4(),
        sync_state="SYNCED",
    )

    response = staff_client.get(PATH, RANGE)

    assert response.status_code == 200
    assert response.json()["unavailable_calendars"] == []
    assert [
        (item["calendar"], item["google_event_id"], item["google_etag"], item["status"])
        for item in response.json()["items"]
    ] == [(str(selection.id), unlinked.event_id, unlinked.etag, "GOOGLE_ONLY")]


def test_inventory_is_private_and_clinic_failure_does_not_block_personal_refresh(
    staff, staff_client, contact, monkeypatch
):
    other = get_user_model().objects.create_user(username="fictional-other")
    own_connection, own_selection = connection_for(staff, "own")
    other_connection, other_selection = connection_for(other, "other")
    Calendar.objects.create(google_calendar_id="clinic@example.invalid", label="Clínica")
    provider = FakeCalendar()
    first = provider.create_event(
        calendar_id=own_selection.google_calendar_id,
        request_key=uuid.uuid4(),
        draft=EventDraft("Evento Teste", START, START + timedelta(minutes=30)),
    )
    second = provider.create_event(
        calendar_id=own_selection.google_calendar_id,
        request_key=uuid.uuid4(),
        draft=EventDraft("Outro Evento Teste", START, START + timedelta(minutes=30)),
    )
    own_row = Appointment.objects.create(
        personal_connection=own_connection,
        personal_google_calendar_id=own_selection.google_calendar_id,
        google_subject_at_booking=own_connection.google_subject,
        google_event_id=first.event_id,
        google_etag=first.etag,
        contact=contact,
        created_by=staff,
        starts_at=START,
        ends_at=START + timedelta(minutes=30),
        client_request_key=uuid.uuid4(),
        sync_state="SYNCED",
    )
    other_row = Appointment.objects.create(
        personal_connection=other_connection,
        personal_google_calendar_id=other_selection.google_calendar_id,
        google_subject_at_booking=other_connection.google_subject,
        google_event_id=second.event_id,
        google_etag=second.etag,
        contact=contact,
        created_by=other,
        starts_at=START,
        ends_at=START + timedelta(minutes=30),
        client_request_key=uuid.uuid4(),
        sync_state="SYNCED",
    )
    provider.update_event(
        calendar_id=own_selection.google_calendar_id,
        event_id=first.event_id,
        etag=first.etag,
        draft=EventDraft(
            "Evento Teste", START + timedelta(hours=1), START + timedelta(hours=1, minutes=30)
        ),
    )
    provider.update_event(
        calendar_id=other_selection.google_calendar_id,
        event_id=second.event_id,
        etag=second.etag,
        draft=EventDraft(
            "Outro Evento Teste",
            START + timedelta(hours=1),
            START + timedelta(hours=1, minutes=30),
        ),
    )
    monkeypatch.setattr(providers, "calendar_for_connection", lambda row: provider)
    monkeypatch.setattr(providers, "calendar", lambda: pytest.fail("clinic grant was used"))

    own = staff_client.get(PATH, RANGE)
    other_client = Client()
    other_client.force_login(other)
    theirs = other_client.get(PATH, RANGE)
    assert own.status_code == theirs.status_code == 200
    # A shared Google grant must not reveal another staff member's consultation.
    assert own.json()["items"] == []
    assert theirs.json()["items"] == []
    assert own_connection != other_connection
    assert staff_client.post("/api/v1/calendars/personal/sync").status_code == 200
    own_row.refresh_from_db()
    other_row.refresh_from_db()
    assert own_row.starts_at == START + timedelta(hours=1)
    assert other_row.starts_at == START


def test_clinic_link_on_selected_calendar_is_not_offered_again(
    staff, staff_client, contact, monkeypatch
):
    _, selection = connection_for(staff, "Pessoal")
    clinic = Calendar.objects.create(
        google_calendar_id=selection.google_calendar_id, label="Clínica"
    )
    provider = FakeCalendar()
    event = provider.create_event(
        calendar_id=selection.google_calendar_id,
        request_key=uuid.uuid4(),
        draft=EventDraft("Consulta Teste", START, START + timedelta(minutes=30)),
    )
    monkeypatch.setattr(providers, "calendar_for_connection", lambda row: provider)
    Appointment.objects.create(
        calendar=clinic,
        google_event_id=event.event_id,
        contact=contact,
        created_by=staff,
        starts_at=START,
        ends_at=START + timedelta(minutes=30),
        client_request_key=uuid.uuid4(),
        sync_state="SYNCED",
    )
    assert staff_client.get(PATH, RANGE).json()["items"] == []


def test_revoked_personal_grant_has_no_import_candidates(staff, staff_client, monkeypatch):
    _, selection = connection_for(staff, "Pessoal")

    class Revoked:
        def list_events(self, **kwargs):
            raise CalendarAuthorizationRequired()

    monkeypatch.setattr(providers, "calendar_for_connection", lambda row: Revoked())
    response = staff_client.get(PATH, RANGE)
    assert response.status_code == 200
    assert response.json()["items"] == []
    assert response.json()["unavailable_calendars"] == [str(selection.id)]
    assert response.json()["reconnect_required"] is True


def test_existing_reconnect_state_is_explicit_without_calling_google(
    staff, staff_client, monkeypatch
):
    connection, selection = connection_for(staff, "Pessoal")
    connection.state = GoogleCalendarConnection.State.RECONNECT_REQUIRED
    connection.save(update_fields=["state"])
    monkeypatch.setattr(
        providers, "calendar_for_connection", lambda row: pytest.fail("revoked grant was used")
    )
    response = staff_client.get(PATH, RANGE)
    assert response.status_code == 200
    assert response.json()["items"] == []
    assert response.json()["unavailable_calendars"] == [str(selection.id)]
    assert response.json()["reconnect_required"] is True


def test_same_event_id_on_unrelated_calendar_remains_an_import_candidate(
    staff, staff_client, contact, monkeypatch
):
    connection, selection = connection_for(staff, "Pessoal")
    provider = FakeCalendar()
    event = provider.create_event(
        calendar_id=selection.google_calendar_id,
        request_key=uuid.uuid4(),
        draft=EventDraft("Evento Teste", START, START + timedelta(minutes=30)),
    )
    monkeypatch.setattr(providers, "calendar_for_connection", lambda row: provider)
    Appointment.objects.create(
        personal_connection=connection,
        personal_google_calendar_id="unrelated@example.invalid",
        google_subject_at_booking=connection.google_subject,
        google_event_id=event.event_id,
        contact=contact,
        created_by=staff,
        starts_at=START,
        ends_at=START + timedelta(minutes=30),
        client_request_key=uuid.uuid4(),
        sync_state="SYNCED",
    )
    response = staff_client.get(PATH, RANGE)
    assert response.status_code == 200
    assert [item["google_event_id"] for item in response.json()["items"]] == [event.event_id]
