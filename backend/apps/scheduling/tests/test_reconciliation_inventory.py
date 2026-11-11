"""Read-only clinic reconciliation uses calendar identity and provider event IDs."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from django.contrib.auth import get_user_model
from django.test import Client

from apps.accounts.services import save_google_connection
from apps.integrations import providers
from apps.integrations.calendar import EventDraft, FakeCalendar
from apps.integrations.errors import ProviderUnavailable
from apps.scheduling.models import Appointment, Calendar

pytestmark = pytest.mark.django_db
START = datetime(2026, 9, 24, 9, tzinfo=UTC)
RANGE = {"start": "2026-09-24T09:00:00Z", "end": "2026-09-24T10:00:00Z"}
PATH = "/api/v1/appointments/reconciliation"


def clinic_appointment(*, calendar, contact, staff, event_id=None, state="CONFIRMED"):
    return Appointment.objects.create(
        calendar=calendar,
        contact=contact,
        created_by=staff,
        starts_at=START,
        ends_at=START + timedelta(minutes=30),
        client_request_key=uuid.uuid4(),
        google_event_id=event_id,
        state=state,
    )


def test_inventory_deduplicates_linked_event_and_identifies_each_missing_side(
    staff_client, staff, contact, monkeypatch
):
    calendar = Calendar.objects.create(google_calendar_id="clinic-test", label="Clínica")
    provider = FakeCalendar()
    monkeypatch.setattr(providers, "calendar", lambda: provider)
    draft = EventDraft("Consulta de teste", START, START + timedelta(minutes=30))
    matched = provider.create_event(
        calendar_id="clinic-test", request_key=uuid.uuid4(), draft=draft
    )
    external = provider.create_event(
        calendar_id="clinic-test", request_key=uuid.uuid4(), draft=draft
    )
    linked = clinic_appointment(
        calendar=calendar, contact=contact, staff=staff, event_id=matched.event_id
    )
    missing = clinic_appointment(
        calendar=calendar, contact=contact, staff=staff, event_id="missing"
    )

    response = staff_client.get(PATH, RANGE)

    assert response.status_code == 200
    items = response.json()["items"]
    assert len(items) == 3
    assert {
        (item["appointment_id"], item["status"]) for item in items if item["appointment_id"]
    } == {
        (str(linked.id), "MATCHED"),
        (str(missing.id), "BACKEND_ONLY"),
    }
    assert [
        (item["google_event_id"], item["status"]) for item in items if not item["appointment_id"]
    ] == [(external.event_id, "GOOGLE_ONLY")]
    assert response.json()["unavailable_calendars"] == []
    assert Appointment.objects.count() == 2


def test_inactive_calendar_record_is_visible_without_reading_its_fake_provider(
    staff_client, staff, contact, monkeypatch
):
    inactive = Calendar.objects.create(
        google_calendar_id="dev-clinic@example.invalid", label="Demonstração", is_active=False
    )
    row = clinic_appointment(calendar=inactive, contact=contact, staff=staff, event_id="dev-fake")
    monkeypatch.setattr(providers, "calendar", lambda: pytest.fail("inactive provider was read"))

    response = staff_client.get(PATH, RANGE)

    assert response.status_code == 200
    assert response.json()["items"] == [
        {
            "appointment_id": str(row.id),
            "appointment_version": row.version,
            "calendar": str(inactive.id),
            "calendar_name": "Demonstração",
            "calendar_active": False,
            "google_event_id": "dev-fake",
            "google_etag": None,
            "pending_export_target": None,
            "appointment_state": "CONFIRMED",
            "sync_state": "PENDING",
            "contact_name": contact.display_name,
            "title": "Consulta",
            "starts_at": "2026-09-24T10:00:00+01:00",
            "ends_at": "2026-09-24T10:30:00+01:00",
            "status": "BACKEND_ONLY",
        }
    ]


def test_moved_event_is_not_mistaken_for_missing_event(staff_client, staff, contact, monkeypatch):
    calendar = Calendar.objects.create(google_calendar_id="clinic-test", label="Clínica")
    provider = FakeCalendar()
    monkeypatch.setattr(providers, "calendar", lambda: provider)
    moved = provider.create_event(
        calendar_id="clinic-test",
        request_key=uuid.uuid4(),
        draft=EventDraft(
            "Consulta", START + timedelta(days=1), START + timedelta(days=1, minutes=30)
        ),
    )
    row = clinic_appointment(
        calendar=calendar, contact=contact, staff=staff, event_id=moved.event_id
    )

    response = staff_client.get(PATH, RANGE)

    assert response.status_code == 200
    assert [(item["appointment_id"], item["status"]) for item in response.json()["items"]] == [
        (str(row.id), "MOVED_IN_GOOGLE")
    ]


def test_linked_event_moved_into_period_is_not_google_only(
    staff_client, staff, contact, monkeypatch
):
    calendar = Calendar.objects.create(google_calendar_id="clinic-test", label="Clínica")
    provider = FakeCalendar()
    monkeypatch.setattr(providers, "calendar", lambda: provider)
    event = provider.create_event(
        calendar_id="clinic-test",
        request_key=uuid.uuid4(),
        draft=EventDraft("Consulta", START, START + timedelta(minutes=30)),
    )
    row = clinic_appointment(
        calendar=calendar, contact=contact, staff=staff, event_id=event.event_id
    )
    row.starts_at += timedelta(days=1)
    row.ends_at += timedelta(days=1)
    row.save(update_fields=["starts_at", "ends_at"])

    response = staff_client.get(PATH, RANGE)

    assert [(item["appointment_id"], item["status"]) for item in response.json()["items"]] == [
        (str(row.id), "MOVED_IN_GOOGLE")
    ]


def test_provider_failure_is_unverified_instead_of_missing(
    staff_client, staff, contact, monkeypatch
):
    calendar = Calendar.objects.create(google_calendar_id="clinic-test", label="Clínica")
    row = clinic_appointment(calendar=calendar, contact=contact, staff=staff, event_id="linked")

    class Unavailable:
        def list_events(self, **kwargs):
            raise ProviderUnavailable()

    monkeypatch.setattr(providers, "calendar", lambda: Unavailable())
    response = staff_client.get(PATH, RANGE)

    assert response.status_code == 200
    assert [(item["appointment_id"], item["status"]) for item in response.json()["items"]] == [
        (str(row.id), "UNVERIFIED")
    ]
    assert response.json()["unavailable_calendars"] == [str(calendar.id)]


def test_cancelled_record_is_never_a_missing_consultation(
    staff_client, staff, contact, monkeypatch
):
    calendar = Calendar.objects.create(google_calendar_id="clinic-test", label="Clínica")
    row = clinic_appointment(
        calendar=calendar, contact=contact, staff=staff, event_id="cancelled", state="CANCELLED"
    )
    monkeypatch.setattr(providers, "calendar", lambda: FakeCalendar())

    response = staff_client.get(PATH, RANGE)

    assert [(item["appointment_id"], item["status"]) for item in response.json()["items"]] == [
        (str(row.id), "CANCELLED")
    ]


def test_active_google_event_linked_to_cancelled_backend_record_is_a_conflict(
    staff_client, staff, contact, monkeypatch
):
    calendar = Calendar.objects.create(google_calendar_id="clinic-test", label="Clínica")
    provider = FakeCalendar()
    monkeypatch.setattr(providers, "calendar", lambda: provider)
    event = provider.create_event(
        calendar_id="clinic-test",
        request_key=uuid.uuid4(),
        draft=EventDraft("Consulta", START, START + timedelta(minutes=30)),
    )
    row = clinic_appointment(
        calendar=calendar, contact=contact, staff=staff, event_id=event.event_id, state="CANCELLED"
    )

    response = staff_client.get(PATH, RANGE)

    assert [(item["appointment_id"], item["status"]) for item in response.json()["items"]] == [
        (str(row.id), "CANCELLED_IN_BACKEND")
    ]


def test_cancelled_record_checks_linked_google_event_moved_out_of_period(
    staff_client, staff, contact, monkeypatch
):
    calendar = Calendar.objects.create(google_calendar_id="clinic-test", label="Clínica")
    provider = FakeCalendar()
    monkeypatch.setattr(providers, "calendar", lambda: provider)
    moved = provider.create_event(
        calendar_id="clinic-test",
        request_key=uuid.uuid4(),
        draft=EventDraft(
            "Consulta", START + timedelta(days=1), START + timedelta(days=1, minutes=30)
        ),
    )
    row = clinic_appointment(
        calendar=calendar, contact=contact, staff=staff, event_id=moved.event_id, state="CANCELLED"
    )

    response = staff_client.get(PATH, RANGE)

    assert [(item["appointment_id"], item["status"]) for item in response.json()["items"]] == [
        (str(row.id), "CANCELLED_IN_BACKEND")
    ]


def test_inventory_requires_sign_in_and_never_lists_private_appointments(
    staff_client, staff, contact
):
    connection = save_google_connection(
        actor=staff,
        google_subject="fictional-subject",
        account_email="staff@example.invalid",
        refresh_token="fictional-token",
        scopes="calendar.events",
    )
    private = Appointment.objects.create(
        personal_connection=connection,
        google_subject_at_booking=connection.google_subject,
        personal_google_calendar_id="staff@example.invalid",
        contact=contact,
        created_by=staff,
        starts_at=START,
        ends_at=START + timedelta(minutes=30),
        client_request_key=uuid.uuid4(),
    )

    assert Client().get(PATH, RANGE).status_code == 401
    own = staff_client.get(PATH, RANGE)
    assert own.status_code == 200
    assert str(private.id) not in str(own.json())


def test_shared_clinic_calendar_does_not_reveal_another_staff_personal_event(
    staff, contact, monkeypatch
):
    Calendar.objects.create(google_calendar_id="shared-test", label="Clínica")
    provider = FakeCalendar()
    monkeypatch.setattr(providers, "calendar", lambda: provider)
    event = provider.create_event(
        calendar_id="shared-test",
        request_key=uuid.uuid4(),
        draft=EventDraft("Consulta privada", START, START + timedelta(minutes=30)),
    )
    connection = save_google_connection(
        actor=staff,
        google_subject="fictional-owner-subject",
        account_email="owner@example.invalid",
        refresh_token="fictional-token",
        scopes="calendar.events",
    )
    Appointment.objects.create(
        personal_connection=connection,
        google_subject_at_booking=connection.google_subject,
        personal_google_calendar_id="shared-test",
        contact=contact,
        created_by=staff,
        starts_at=START,
        ends_at=START + timedelta(minutes=30),
        client_request_key=uuid.uuid4(),
        google_event_id=event.event_id,
    )
    other = get_user_model().objects.create_user(username="fictional-other")
    other_client = Client()
    other_client.force_login(other)

    response = other_client.get(PATH, RANGE)

    assert response.status_code == 200
    assert response.json()["items"] == []
