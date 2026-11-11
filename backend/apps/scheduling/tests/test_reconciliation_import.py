"""Explicit Google-to-backend consultation import."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from apps.accounts.models import GoogleCalendarConnection
from apps.integrations import providers
from apps.integrations.calendar import EventDraft, FakeCalendar
from apps.scheduling.models import Appointment, Calendar

pytestmark = pytest.mark.django_db
PATH = "/api/v1/appointments/reconciliation/import"
START = datetime(2026, 9, 24, 9, tzinfo=UTC)


def setup_event(monkeypatch):
    calendar = Calendar.objects.create(google_calendar_id="clinic-test", label="Clínica")
    provider = FakeCalendar()
    event = provider.create_event(
        calendar_id="clinic-test",
        request_key=uuid.uuid4(),
        draft=EventDraft(
            title="Consulta teste", starts_at=START, ends_at=START + timedelta(minutes=30)
        ),
    )
    monkeypatch.setattr(providers, "calendar", lambda: provider)
    return calendar, provider, event


def import_event(client, calendar, event, contact):
    return client.post(
        PATH,
        {
            "calendar": str(calendar.id),
            "google_event_id": event.event_id,
            "reviewed_etag": event.etag,
            "contact": str(contact.id),
        },
        content_type="application/json",
    )


def test_selected_event_and_contact_become_one_linked_appointment(
    staff_client, staff, contact, monkeypatch
):
    calendar, _, event = setup_event(monkeypatch)
    first = import_event(staff_client, calendar, event, contact)
    second = import_event(staff_client, calendar, event, contact)
    assert first.status_code == second.status_code == 200
    row = Appointment.objects.get(calendar=calendar, google_event_id=event.event_id)
    assert row.contact == contact
    assert row.created_by == staff
    assert row.sync_state == "SYNCED"
    assert row.google_recurring_event_id == ""
    assert (
        Appointment.objects.filter(calendar=calendar, google_event_id=event.event_id).count() == 1
    )


def test_import_refuses_unverified_or_conflicting_event(staff_client, staff, contact, monkeypatch):
    calendar, provider, event = setup_event(monkeypatch)
    missing = staff_client.post(
        PATH,
        {
            "calendar": str(calendar.id),
            "google_event_id": "missing-test",
            "reviewed_etag": event.etag,
            "contact": str(contact.id),
        },
        content_type="application/json",
    )
    assert missing.status_code != 200
    Appointment.objects.create(
        calendar=calendar,
        contact=contact,
        created_by=staff,
        starts_at=START,
        ends_at=START + timedelta(minutes=30),
        client_request_key=uuid.uuid4(),
    )
    assert import_event(staff_client, calendar, event, contact).status_code == 409
    assert Appointment.objects.filter(google_event_id=event.event_id).count() == 0


def test_import_requires_explicit_contact_and_rejects_inactive_calendar(
    staff_client, contact, monkeypatch
):
    calendar, _, event = setup_event(monkeypatch)
    invalid = staff_client.post(
        PATH,
        {"calendar": str(calendar.id), "google_event_id": event.event_id},
        content_type="application/json",
    )
    assert invalid.status_code == 400
    calendar.is_active = False
    calendar.save(update_fields=["is_active"])
    assert import_event(staff_client, calendar, event, contact).status_code != 200


def test_import_refuses_event_changed_after_review(staff_client, contact, monkeypatch):
    calendar, provider, event = setup_event(monkeypatch)
    provider.update_event(
        calendar_id="clinic-test",
        event_id=event.event_id,
        etag=event.etag,
        draft=EventDraft(
            title="Consulta teste",
            starts_at=START + timedelta(hours=1),
            ends_at=START + timedelta(hours=1, minutes=30),
        ),
    )
    assert import_event(staff_client, calendar, event, contact).status_code == 409
    assert Appointment.objects.count() == 0


def test_import_refuses_event_already_linked_to_personal_consultation(
    staff_client, staff, contact, monkeypatch
):
    calendar, _, event = setup_event(monkeypatch)
    connection = GoogleCalendarConnection.objects.create(
        user=staff,
        google_subject="fictional-subject",
        account_email="staff@example.invalid",
        refresh_token="fictional-grant",
        scopes="calendar.events",
    )
    Appointment.objects.create(
        personal_connection=connection,
        google_subject_at_booking="fictional-subject",
        personal_google_calendar_id="clinic-test",
        google_event_id=event.event_id,
        contact=contact,
        created_by=staff,
        starts_at=START,
        ends_at=START + timedelta(minutes=30),
        client_request_key=uuid.uuid4(),
        sync_state="SYNCED",
    )
    assert import_event(staff_client, calendar, event, contact).status_code == 409
    assert Appointment.objects.count() == 1
