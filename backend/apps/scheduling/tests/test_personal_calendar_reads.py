from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from django.contrib.auth import get_user_model
from django.test import Client

from apps.accounts.models import GoogleCalendarSelection
from apps.accounts.services import save_google_connection
from apps.integrations import providers
from apps.integrations.calendar import CalendarEvent
from apps.integrations.errors import ProviderUnavailable
from apps.integrations.google_calendar import CalendarAuthorizationRequired
from apps.scheduling.models import Appointment, Calendar

RANGE = {"start": "2026-09-24T00:00:00Z", "end": "2026-09-25T00:00:00Z"}


@pytest.mark.django_db
def test_personal_events_use_own_grant_and_remain_invisible_to_other_staff(
    staff, staff_client, settings, monkeypatch
):
    settings.INTEGRATIONS = "live"
    settings.GOOGLE_REFRESH_TOKEN = ""
    Calendar.objects.create(google_calendar_id="clinic@example.invalid", label="Clínica")
    other = get_user_model().objects.create_user(username="fictional-other")
    first = save_google_connection(
        actor=staff,
        google_subject="fictional-first",
        account_email="first@example.invalid",
        refresh_token="fictional-first-token",
        scopes="calendar.events",
    )
    second = save_google_connection(
        actor=other,
        google_subject="fictional-second",
        account_email="second@example.invalid",
        refresh_token="fictional-second-token",
        scopes="calendar.events",
    )
    a = GoogleCalendarSelection.objects.create(
        connection=first, google_calendar_id="shared@example.invalid", label="Agenda A"
    )
    b = GoogleCalendarSelection.objects.create(
        connection=second, google_calendar_id="shared@example.invalid", label="Agenda B"
    )
    used = []

    class Provider:
        def __init__(self, connection):
            self.connection = connection

        def list_events(self, *, calendar_id, start, end):
            used.append((self.connection.user_id, self.connection.refresh_token, calendar_id))
            instant = datetime(2026, 9, 24, 9, tzinfo=UTC)
            return [
                CalendarEvent(
                    event_id=f"event-{self.connection.user_id}",
                    etag="fictional-etag",
                    title=f"Evento {self.connection.user.username}",
                    starts_at=instant,
                    ends_at=instant + timedelta(hours=1),
                )
            ]

    monkeypatch.setattr(providers, "calendar_for_connection", lambda row: Provider(row))
    own = staff_client.get("/api/v1/calendar-events", RANGE)
    assert own.status_code == 200
    assert len(own.json()) == 1
    assert own.json()[0]["calendar"] == str(a.id)
    assert own.json()[0]["title"] == f"Evento {staff.username}"
    options = staff_client.get("/api/v1/agenda/options").json()
    assert options["personal_calendars"] == [{"id": str(a.id), "label": "Agenda A"}]
    assert str(b.id) not in str(options)
    other_client = Client()
    other_client.force_login(other)
    theirs = other_client.get("/api/v1/calendar-events", RANGE)
    assert theirs.json()[0]["calendar"] == str(b.id)
    assert theirs.json()[0]["title"] == "Evento fictional-other"
    assert used == [
        (staff.id, "fictional-first-token", "shared@example.invalid"),
        (other.id, "fictional-second-token", "shared@example.invalid"),
    ]


@pytest.mark.django_db
def test_unselected_personal_calendar_is_never_read(staff, staff_client, settings, monkeypatch):
    settings.INTEGRATIONS = "live"
    save_google_connection(
        actor=staff,
        google_subject="fictional-sub",
        account_email="staff@example.invalid",
        refresh_token="fictional-token",
        scopes="calendar.events",
    )
    monkeypatch.setattr(
        providers, "calendar_for_connection", lambda row: pytest.fail("unselected grant used")
    )
    assert staff_client.get("/api/v1/calendar-events", RANGE).json() == []


@pytest.mark.django_db
def test_revoked_personal_grant_requires_reconnection(staff, staff_client, settings, monkeypatch):
    settings.INTEGRATIONS = "live"
    connection = save_google_connection(
        actor=staff,
        google_subject="fictional-sub",
        account_email="staff@example.invalid",
        refresh_token="fictional-token",
        scopes="calendar.events",
    )
    GoogleCalendarSelection.objects.create(
        connection=connection, google_calendar_id="personal@example.invalid", label="Pessoal"
    )

    class Revoked:
        def list_events(self, **kwargs):
            raise CalendarAuthorizationRequired()

    monkeypatch.setattr(providers, "calendar_for_connection", lambda row: Revoked())
    response = staff_client.get("/api/v1/calendar-events", RANGE)
    assert response.status_code == 200
    assert response["X-Personal-Calendar-Status"] == "reconnect_required"
    assert response.json() == []
    assert (
        staff_client.get("/api/v1/google-calendar/connection").json()["state"]
        == "RECONNECT_REQUIRED"
    )


@pytest.mark.django_db
def test_revoked_clinic_grant_does_not_hide_selected_personal_events(
    staff, staff_client, settings, monkeypatch
):
    settings.INTEGRATIONS = "live"
    settings.GOOGLE_CLIENT_ID = "fictional-id"
    settings.GOOGLE_CLIENT_SECRET = "fictional-secret"
    settings.GOOGLE_REFRESH_TOKEN = "revoked-fictional-clinic"
    Calendar.objects.create(google_calendar_id="clinic@example.invalid", label="Clínica")
    connection = save_google_connection(
        actor=staff,
        google_subject="fictional-sub",
        account_email="staff@example.invalid",
        refresh_token="fictional-personal",
        scopes="calendar.events",
    )
    selected = GoogleCalendarSelection.objects.create(
        connection=connection, google_calendar_id="personal@example.invalid", label="Pessoal"
    )

    class RevokedClinic:
        def list_events(self, **kwargs):
            raise CalendarAuthorizationRequired()

    class Personal:
        def list_events(self, **kwargs):
            instant = datetime(2026, 9, 24, 9, tzinfo=UTC)
            return [
                CalendarEvent(
                    "personal-test", "etag", "Evento pessoal", instant, instant + timedelta(hours=1)
                )
            ]

    monkeypatch.setattr(providers, "calendar", lambda: RevokedClinic())
    monkeypatch.setattr(providers, "calendar_for_connection", lambda row: Personal())
    response = staff_client.get("/api/v1/calendar-events", RANGE)
    assert response.status_code == 200
    assert response["X-Clinic-Calendar-Status"] == "authorization_required"
    assert response.json()[0]["calendar"] == str(selected.id)


@pytest.mark.django_db
def test_revoked_personal_grant_preserves_clinic_external_events(
    staff, staff_client, settings, monkeypatch
):
    settings.INTEGRATIONS = "live"
    settings.GOOGLE_CLIENT_ID = "fictional-id"
    settings.GOOGLE_CLIENT_SECRET = "fictional-secret"
    settings.GOOGLE_REFRESH_TOKEN = "fictional-clinic-grant"
    clinic = Calendar.objects.create(google_calendar_id="clinic@example.invalid", label="Clínica")
    connection = save_google_connection(
        actor=staff,
        google_subject="fictional-sub",
        account_email="staff@example.invalid",
        refresh_token="fictional-personal",
        scopes="calendar.events",
    )
    GoogleCalendarSelection.objects.create(
        connection=connection, google_calendar_id="personal@example.invalid", label="Pessoal"
    )

    class Clinic:
        def list_events(self, **kwargs):
            instant = datetime(2026, 9, 24, 9, tzinfo=UTC)
            return [
                CalendarEvent(
                    "clinic-test", "etag", "Evento clínica", instant, instant + timedelta(hours=1)
                )
            ]

    class Revoked:
        def list_events(self, **kwargs):
            raise CalendarAuthorizationRequired()

    monkeypatch.setattr(providers, "calendar", lambda: Clinic())
    monkeypatch.setattr(providers, "calendar_for_connection", lambda row: Revoked())
    response = staff_client.get("/api/v1/calendar-events", RANGE)
    assert response.status_code == 200
    assert response["X-Personal-Calendar-Status"] == "reconnect_required"
    assert response.json()[0]["calendar"] == str(clinic.id)
    assert response.json()[0]["title"] == "Evento clínica"


@pytest.mark.django_db
@pytest.mark.parametrize("failing_grant", ["clinic", "personal"])
def test_transient_failure_preserves_events_from_other_grant(
    staff, staff_client, settings, monkeypatch, failing_grant
):
    settings.INTEGRATIONS = "live"
    settings.GOOGLE_CLIENT_ID = "fictional-id"
    settings.GOOGLE_CLIENT_SECRET = "fictional-secret"
    settings.GOOGLE_REFRESH_TOKEN = "fictional-clinic-grant"
    clinic = Calendar.objects.create(google_calendar_id="clinic@example.invalid", label="Clínica")
    connection = save_google_connection(
        actor=staff,
        google_subject="fictional-sub",
        account_email="staff@example.invalid",
        refresh_token="fictional-personal",
        scopes="calendar.events",
    )
    personal = GoogleCalendarSelection.objects.create(
        connection=connection, google_calendar_id="personal@example.invalid", label="Pessoal"
    )

    class Provider:
        def __init__(self, grant):
            self.grant = grant

        def list_events(self, **kwargs):
            if self.grant == failing_grant:
                raise ProviderUnavailable()
            instant = datetime(2026, 9, 24, 9, tzinfo=UTC)
            return [
                CalendarEvent(
                    self.grant, "etag", "Evento Teste", instant, instant + timedelta(hours=1)
                )
            ]

    monkeypatch.setattr(providers, "calendar", lambda: Provider("clinic"))
    monkeypatch.setattr(providers, "calendar_for_connection", lambda row: Provider("personal"))
    response = staff_client.get("/api/v1/calendar-events", RANGE)
    assert response.status_code == 200
    other = personal if failing_grant == "clinic" else clinic
    assert response.json()[0]["calendar"] == str(other.id)
    header = (
        "X-Clinic-Calendar-Status" if failing_grant == "clinic" else "X-Personal-Calendar-Status"
    )
    assert response[header] == "unavailable"


@pytest.mark.django_db
def test_personal_selection_of_clinic_calendar_does_not_duplicate_bookings_or_events(
    staff, staff_client, contact, settings, monkeypatch
):
    settings.INTEGRATIONS = "live"
    settings.GOOGLE_CLIENT_ID = "fictional-id"
    settings.GOOGLE_CLIENT_SECRET = "fictional-secret"
    settings.GOOGLE_REFRESH_TOKEN = "fictional-clinic-grant"
    clinic = Calendar.objects.create(google_calendar_id="shared@example.invalid", label="Clínica")
    instant = datetime(2026, 9, 24, 9, tzinfo=UTC)
    Appointment.objects.create(
        calendar=clinic,
        contact=contact,
        created_by=staff,
        starts_at=instant,
        ends_at=instant + timedelta(hours=1),
        client_request_key=uuid4(),
        google_event_id="booked-event",
    )
    connection = save_google_connection(
        actor=staff,
        google_subject="fictional-sub",
        account_email="staff@example.invalid",
        refresh_token="fictional-personal",
        scopes="calendar.events",
    )
    selection = GoogleCalendarSelection.objects.create(
        connection=connection, google_calendar_id=clinic.google_calendar_id, label="Pessoal"
    )

    class Provider:
        def __init__(self, personal):
            self.personal = personal

        def list_events(self, **kwargs):
            ids = ["booked-event", "shared-external"]
            if self.personal:
                ids.append("personal-extra")
            return [
                CalendarEvent(
                    event_id, "etag", "Evento Teste", instant, instant + timedelta(hours=1)
                )
                for event_id in ids
            ]

    monkeypatch.setattr(providers, "calendar", lambda: Provider(False))
    monkeypatch.setattr(providers, "calendar_for_connection", lambda row: Provider(True))
    response = staff_client.get("/api/v1/calendar-events", RANGE)
    assert response.status_code == 200
    assert [(event["id"], event["calendar"]) for event in response.json()] == [
        ("shared-external", str(clinic.id)),
        ("personal-extra", str(selection.id)),
    ]


@pytest.mark.django_db
def test_late_old_grant_failure_cannot_invalidate_new_connection(staff, settings):
    from apps.accounts.services import mark_google_reconnect_required

    settings.INTEGRATIONS = "live"
    first = save_google_connection(
        actor=staff,
        google_subject="fictional-sub",
        account_email="staff@example.invalid",
        refresh_token="old-fictional-grant",
        scopes="calendar.events",
    )
    old_grant_version = first.grant_version
    save_google_connection(
        actor=staff,
        google_subject="fictional-sub",
        account_email="staff@example.invalid",
        refresh_token="new-fictional-grant",
        scopes="calendar.events",
    )
    mark_google_reconnect_required(user=staff, grant_version=old_grant_version)
    first.refresh_from_db()
    assert first.state == "CONNECTED"
