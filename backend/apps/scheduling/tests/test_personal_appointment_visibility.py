"""Personal appointments belong to the connected staff account, not the clinic feed."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from django.contrib.auth import get_user_model
from django.test import Client

from apps.accounts.models import GoogleCalendarSelection
from apps.accounts.services import save_google_connection
from apps.integrations import providers
from apps.integrations.calendar import CalendarEvent
from apps.scheduling.models import Appointment, Calendar

pytestmark = pytest.mark.django_db
RANGE = {"start": "2026-09-24T00:00:00Z", "end": "2026-09-25T00:00:00Z"}


def test_personal_appointment_is_private_and_keeps_original_account(
    staff, staff_client, contact, settings
):
    settings.INTEGRATIONS = "live"
    connection = save_google_connection(
        actor=staff,
        google_subject="fictional-account-a",
        account_email="account-a@example.invalid",
        refresh_token="fictional-token-a",
        scopes="calendar.events",
    )
    start = datetime(2026, 9, 24, 9, tzinfo=UTC)
    appointment = Appointment.objects.create(
        calendar=None,
        personal_connection=connection,
        google_subject_at_booking=connection.google_subject,
        personal_google_calendar_id="account-a@example.invalid",
        contact=contact,
        created_by=staff,
        starts_at=start,
        ends_at=start + timedelta(minutes=30),
        client_request_key=uuid4(),
        google_event_id="elpesfictionalevent",
        sync_state="SYNCED",
    )
    own = staff_client.get("/api/v1/appointments", RANGE)
    assert own.status_code == 200
    assert [item["id"] for item in own.json()] == [str(appointment.id)]
    assert own.json()[0]["calendar_name"] == "Google pessoal"

    other = get_user_model().objects.create_user(username="fictional-other")
    other_client = Client()
    other_client.force_login(other)
    theirs = other_client.get("/api/v1/appointments", RANGE)
    assert theirs.status_code == 200
    assert theirs.json() == []
    change = other_client.post(
        f"/api/v1/appointments/{appointment.id}/cancel",
        {"version": 1, "reason": "Teste"},
        content_type="application/json",
    )
    assert change.status_code == 404

    save_google_connection(
        actor=staff,
        google_subject="fictional-account-b",
        account_email="account-b@example.invalid",
        refresh_token="fictional-token-b",
        scopes="calendar.events",
    )
    appointment.refresh_from_db()
    assert appointment.google_subject_at_booking == "fictional-account-a"
    assert appointment.personal_google_calendar_id == "account-a@example.invalid"
    assert appointment.personal_connection_id == connection.id


def test_clinic_appointments_remain_visible_to_staff(staff, staff_client, contact):
    start = datetime(2026, 9, 24, 9, tzinfo=UTC)
    calendar = Calendar.objects.create(google_calendar_id="clinic@example.invalid", label="Clínica")
    appointment = Appointment.objects.create(
        calendar=calendar,
        contact=contact,
        created_by=staff,
        starts_at=start,
        ends_at=start + timedelta(minutes=30),
        client_request_key=uuid4(),
    )
    other = get_user_model().objects.create_user(username="fictional-other")
    other_client = Client()
    other_client.force_login(other)
    assert [item["id"] for item in other_client.get("/api/v1/appointments", RANGE).json()] == [
        str(appointment.id)
    ]


def test_personal_consultation_does_not_reappear_as_external_event_for_shared_reader(
    staff, contact, settings, monkeypatch
):
    settings.INTEGRATIONS = "live"
    other = get_user_model().objects.create_user(username="fictional-shared-reader")
    owner_connection = save_google_connection(
        actor=staff,
        google_subject="fictional-owner",
        account_email="owner@example.invalid",
        refresh_token="fictional-owner-token",
        scopes="calendar.events",
    )
    reader_connection = save_google_connection(
        actor=other,
        google_subject="fictional-reader",
        account_email="reader@example.invalid",
        refresh_token="fictional-reader-token",
        scopes="calendar.events",
    )
    GoogleCalendarSelection.objects.create(
        connection=reader_connection,
        google_calendar_id="shared@example.invalid",
        label="Partilhado",
    )
    start = datetime(2026, 9, 24, 9, tzinfo=UTC)
    Appointment.objects.create(
        calendar=None,
        personal_connection=owner_connection,
        google_subject_at_booking=owner_connection.google_subject,
        personal_google_calendar_id="shared@example.invalid",
        contact=contact,
        created_by=staff,
        starts_at=start,
        ends_at=start + timedelta(minutes=30),
        client_request_key=uuid4(),
        google_event_id="elpesfictionalshared",
        sync_state="SYNCED",
    )

    class SharedCalendar:
        def list_events(self, **kwargs):
            return [
                CalendarEvent(
                    "elpesfictionalshared",
                    "fictional-etag",
                    "Consulta privada",
                    start,
                    start + timedelta(minutes=30),
                )
            ]

    monkeypatch.setattr(providers, "calendar_for_connection", lambda connection: SharedCalendar())
    other_client = Client()
    other_client.force_login(other)
    response = other_client.get("/api/v1/calendar-events", RANGE)
    assert response.status_code == 200
    assert response.json() == []


def test_same_event_id_on_another_calendar_remains_visible(staff, contact, settings, monkeypatch):
    settings.INTEGRATIONS = "live"
    other = get_user_model().objects.create_user(username="fictional-other-calendar")
    owner_connection = save_google_connection(
        actor=staff,
        google_subject="fictional-owner",
        account_email="owner@example.invalid",
        refresh_token="fictional-owner-token",
        scopes="calendar.events",
    )
    reader_connection = save_google_connection(
        actor=other,
        google_subject="fictional-reader",
        account_email="reader@example.invalid",
        refresh_token="fictional-reader-token",
        scopes="calendar.events",
    )
    GoogleCalendarSelection.objects.create(
        connection=reader_connection,
        google_calendar_id="different@example.invalid",
        label="Outro calendário",
    )
    start = datetime(2026, 9, 24, 9, tzinfo=UTC)
    Appointment.objects.create(
        calendar=None,
        personal_connection=owner_connection,
        google_subject_at_booking=owner_connection.google_subject,
        personal_google_calendar_id="owner-calendar@example.invalid",
        contact=contact,
        created_by=staff,
        starts_at=start,
        ends_at=start + timedelta(minutes=30),
        client_request_key=uuid4(),
        google_event_id="elpesfictionalcollision",
        sync_state="SYNCED",
    )

    class DifferentCalendar:
        def list_events(self, **kwargs):
            return [
                CalendarEvent(
                    "elpesfictionalcollision",
                    "fictional-etag",
                    "Evento independente",
                    start,
                    start + timedelta(minutes=30),
                )
            ]

    monkeypatch.setattr(
        providers, "calendar_for_connection", lambda connection: DifferentCalendar()
    )
    other_client = Client()
    other_client.force_login(other)
    response = other_client.get("/api/v1/calendar-events", RANGE)
    assert response.status_code == 200
    assert [event["title"] for event in response.json()] == ["Evento independente"]
