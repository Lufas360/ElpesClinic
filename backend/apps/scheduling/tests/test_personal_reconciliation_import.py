"""Explicit, private import from a selected personal Google calendar."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from django.contrib.auth import get_user_model
from django.test import Client

from apps.accounts.models import GoogleCalendarSelection
from apps.accounts.services import save_google_connection
from apps.integrations import providers
from apps.integrations.calendar import CalendarEvent, EventDraft, FakeCalendar
from apps.scheduling.models import Appointment, Calendar

pytestmark = pytest.mark.django_db
PATH = "/api/v1/appointments/reconciliation/personal/import"
START = datetime(2026, 9, 24, 9, tzinfo=UTC)


def setup_event(staff, monkeypatch):
    connection = save_google_connection(
        actor=staff,
        google_subject="fictional-staff-subject",
        account_email="staff@example.invalid",
        refresh_token="fictional-grant",
        scopes="calendar.events",
    )
    selection = GoogleCalendarSelection.objects.create(
        connection=connection, google_calendar_id="personal-test", label="Pessoal"
    )
    provider = FakeCalendar()
    event = provider.create_event(
        calendar_id=selection.google_calendar_id,
        request_key=uuid.uuid4(),
        draft=EventDraft("Evento Teste", START, START + timedelta(minutes=30)),
    )
    monkeypatch.setattr(providers, "calendar_for_connection", lambda row: provider)
    return connection, selection, provider, event


def import_event(client, selection, event, contact, *, etag=None):
    return client.post(
        PATH,
        {
            "calendar": str(selection.id),
            "google_event_id": event.event_id,
            "reviewed_etag": etag or event.etag,
            "contact": str(contact.id),
        },
        content_type="application/json",
    )


def test_import_is_idempotent_linked_and_private(staff, staff_client, contact, monkeypatch):
    connection, selection, _, event = setup_event(staff, monkeypatch)
    first = import_event(staff_client, selection, event, contact)
    second = import_event(staff_client, selection, event, contact)
    assert first.status_code == second.status_code == 200
    assert first.json()["id"] == second.json()["id"]
    row = Appointment.objects.get(google_event_id=event.event_id)
    assert row.contact == contact
    assert row.created_by == staff
    assert row.personal_connection == connection
    assert row.google_subject_at_booking == connection.google_subject
    assert row.personal_google_calendar_id == selection.google_calendar_id
    assert row.google_etag == event.etag
    assert row.google_recurring_event_id == ""
    assert row.calendar_id is None
    assert row.sync_state == "SYNCED"
    assert Appointment.objects.count() == 1
    other = get_user_model().objects.create_user(username="fictional-other")
    other_client = Client()
    other_client.force_login(other)
    agenda = other_client.get(
        "/api/v1/appointments", {"start": "2026-09-24T09:00:00Z", "end": "2026-09-24T10:00:00Z"}
    )
    assert agenda.status_code == 200
    assert agenda.json() == []


def test_other_staff_cannot_import_selected_calendar(staff, contact, monkeypatch):
    _, selection, _, event = setup_event(staff, monkeypatch)
    other = get_user_model().objects.create_user(username="fictional-other")
    other_client = Client()
    other_client.force_login(other)
    assert import_event(other_client, selection, event, contact).status_code == 404
    assert Appointment.objects.count() == 0


def test_import_rechecks_etag_and_requires_contact(staff, staff_client, contact, monkeypatch):
    _, selection, provider, event = setup_event(staff, monkeypatch)
    missing_contact = staff_client.post(
        PATH,
        {
            "calendar": str(selection.id),
            "google_event_id": event.event_id,
            "reviewed_etag": event.etag,
        },
        content_type="application/json",
    )
    assert missing_contact.status_code == 400
    provider.update_event(
        calendar_id=selection.google_calendar_id,
        event_id=event.event_id,
        etag=event.etag,
        draft=EventDraft(
            "Movido", START + timedelta(hours=1), START + timedelta(hours=1, minutes=30)
        ),
    )
    assert import_event(staff_client, selection, event, contact).status_code == 409
    assert Appointment.objects.count() == 0


def test_import_refuses_conflicting_or_clinic_linked_event(
    staff, staff_client, contact, monkeypatch
):
    _, selection, _, event = setup_event(staff, monkeypatch)
    Appointment.objects.create(
        personal_connection=selection.connection,
        google_subject_at_booking=selection.connection.google_subject,
        personal_google_calendar_id=selection.google_calendar_id,
        contact=contact,
        created_by=staff,
        starts_at=START,
        ends_at=START + timedelta(minutes=30),
        client_request_key=uuid.uuid4(),
    )
    assert import_event(staff_client, selection, event, contact).status_code == 409
    Appointment.objects.all().delete()
    clinic = Calendar.objects.create(
        google_calendar_id=selection.google_calendar_id, label="Clínica"
    )
    Appointment.objects.create(
        calendar=clinic,
        google_event_id=event.event_id,
        contact=contact,
        created_by=staff,
        starts_at=START,
        ends_at=START + timedelta(minutes=30),
        client_request_key=uuid.uuid4(),
    )
    assert import_event(staff_client, selection, event, contact).status_code == 409


def test_retry_with_different_contact_is_rejected(staff, staff_client, contact, monkeypatch):
    _, selection, _, event = setup_event(staff, monkeypatch)
    assert import_event(staff_client, selection, event, contact).status_code == 200
    from apps.contacts.models import Contact

    second = Contact.objects.create(display_name="Pessoa Fictícia", source="MANUAL")
    assert import_event(staff_client, selection, event, second).status_code == 409
    assert Appointment.objects.count() == 1


def test_retry_rejects_event_changed_after_import(staff, staff_client, contact, monkeypatch):
    _, selection, provider, event = setup_event(staff, monkeypatch)
    assert import_event(staff_client, selection, event, contact).status_code == 200
    moved = provider.update_event(
        calendar_id=selection.google_calendar_id,
        event_id=event.event_id,
        etag=event.etag,
        draft=EventDraft(
            "Movido", START + timedelta(hours=1), START + timedelta(hours=1, minutes=30)
        ),
    )
    assert import_event(staff_client, selection, event, contact).status_code == 409
    assert import_event(staff_client, selection, moved, contact).status_code == 409
    assert Appointment.objects.count() == 1


def test_retry_rejects_cancelled_event(staff, staff_client, contact, monkeypatch):
    _, selection, provider, event = setup_event(staff, monkeypatch)
    assert import_event(staff_client, selection, event, contact).status_code == 200
    cancelled = provider.cancel_event(
        calendar_id=selection.google_calendar_id,
        event_id=event.event_id,
        etag=event.etag,
    )
    assert import_event(staff_client, selection, cancelled, contact).status_code != 200
    assert Appointment.objects.count() == 1


def test_same_event_id_on_two_calendars_imports_separately(
    staff, staff_client, contact, monkeypatch
):
    connection, first, provider, event = setup_event(staff, monkeypatch)
    second = GoogleCalendarSelection.objects.create(
        connection=connection, google_calendar_id="personal-other", label="Outro"
    )
    other_event = CalendarEvent(
        event.event_id,
        "other-etag",
        "Outro evento",
        START + timedelta(hours=1),
        START + timedelta(hours=1, minutes=30),
    )
    provider.restore_event(
        calendar_id=second.google_calendar_id,
        request_key=uuid.uuid4(),
        event=other_event,
    )
    assert import_event(staff_client, first, event, contact).status_code == 200
    assert import_event(staff_client, second, other_event, contact).status_code == 200
    assert Appointment.objects.count() == 2


def test_reconnected_different_account_does_not_reuse_old_link(
    staff, staff_client, contact, monkeypatch
):
    connection, selection, _, event = setup_event(staff, monkeypatch)
    assert import_event(staff_client, selection, event, contact).status_code == 200
    save_google_connection(
        actor=staff,
        google_subject="fictional-new-subject",
        account_email="new@example.invalid",
        refresh_token="fictional-new-grant",
        scopes="calendar.events",
    )
    connection.refresh_from_db()
    assert connection.google_subject == "fictional-new-subject"
    new_selection = GoogleCalendarSelection.objects.create(
        connection=connection, google_calendar_id=selection.google_calendar_id, label="Novo"
    )
    inventory = staff_client.get(
        "/api/v1/appointments/reconciliation/personal",
        {"start": "2026-09-24T09:00:00Z", "end": "2026-09-24T10:00:00Z"},
    )
    assert inventory.json()["items"] == []
    response = import_event(staff_client, new_selection, event, contact)
    assert response.status_code == 409
    assert Appointment.objects.count() == 1


def test_shared_reader_cannot_import_another_staff_private_event(
    staff, staff_client, contact, monkeypatch
):
    _, selection, _, event = setup_event(staff, monkeypatch)
    assert import_event(staff_client, selection, event, contact).status_code == 200
    other = get_user_model().objects.create_user(username="fictional-reader")
    reader = save_google_connection(
        actor=other,
        google_subject="fictional-reader-subject",
        account_email="reader@example.invalid",
        refresh_token="fictional-reader-grant",
        scopes="calendar.events",
    )
    shared = GoogleCalendarSelection.objects.create(
        connection=reader, google_calendar_id=selection.google_calendar_id, label="Partilhado"
    )
    client = Client()
    client.force_login(other)
    assert import_event(client, shared, event, contact).status_code == 409
    assert Appointment.objects.count() == 1
