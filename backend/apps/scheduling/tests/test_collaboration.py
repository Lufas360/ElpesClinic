import uuid
from datetime import UTC, datetime

import pytest

from apps.contacts.models import Contact
from apps.integrations import providers
from apps.scheduling.models import Appointment, Calendar

pytestmark = pytest.mark.django_db


def test_inline_booking_is_explicit_new_contact_and_retry_safe(staff_client, contact):
    calendar = Calendar.objects.create(google_calendar_id="inline-test", label="Clínica")
    body = {
        "contact_name": contact.display_name,
        "calendar": str(calendar.id),
        "starts_at": "2026-09-25T09:00:00Z",
        "ends_at": "2026-09-25T09:30:00Z",
        "client_request_key": str(uuid.uuid4()),
    }
    providers.reset()
    first = staff_client.post("/api/v1/appointments", body, content_type="application/json")
    assert first.status_code == 201
    assert first.json()["contact"] != str(contact.id)
    assert (
        staff_client.post("/api/v1/appointments", body, content_type="application/json").json()[
            "id"
        ]
        == first.json()["id"]
    )
    assert Contact.objects.count() == 2 and Appointment.objects.count() == 1
    assert first.json()["calendar_name"] == "Clínica" and first.json()["contact_source"] == "MANUAL"
    assert first.json()["contact_stage"] == "PRIMEIRA_CONSULTA_MARCADA"
    changed = {**body, "contact_name": "Outro Teste"}
    assert (
        staff_client.post(
            "/api/v1/appointments", changed, content_type="application/json"
        ).status_code
        == 409
    )


def test_booking_requires_exactly_one_contact_input(staff_client, contact):
    response = staff_client.post(
        "/api/v1/appointments",
        {
            "contact": str(contact.id),
            "contact_name": "Novo Teste",
            "calendar": str(uuid.uuid4()),
            "starts_at": "2026-09-25T09:00:00Z",
            "ends_at": "2026-09-25T09:30:00Z",
            "client_request_key": str(uuid.uuid4()),
        },
        content_type="application/json",
    )
    assert response.status_code == 400 and Appointment.objects.count() == 0


def test_development_provider_recovers_persisted_events_after_restart(settings, contact, staff):
    from apps.scheduling.services import book_appointment, reschedule_appointment

    settings.APP_ENV = "development"
    providers.reset()
    calendar = Calendar.objects.create(google_calendar_id="dev-test", label="Clínica")
    row = book_appointment(
        contact_id=contact.id,
        calendar_id=calendar.id,
        actor=staff,
        starts_at=datetime(2026, 9, 25, 9, tzinfo=UTC),
        ends_at=datetime(2026, 9, 25, 10, tzinfo=UTC),
        client_request_key=uuid.uuid4(),
    )
    providers.reset()
    row = reschedule_appointment(
        appointment=row,
        expected_version=1,
        actor=staff,
        starts_at=datetime(2026, 9, 26, 9, tzinfo=UTC),
        ends_at=datetime(2026, 9, 26, 10, tzinfo=UTC),
    )
    assert row.version == 2 and row.sync_state == "SYNCED"
    providers.reset()


def test_inline_request_cannot_switch_to_existing_contact_mode(staff_client, contact):
    calendar = Calendar.objects.create(google_calendar_id="mode-test", label="Clínica")
    body = {
        "contact_name": "Novo Teste",
        "calendar": str(calendar.id),
        "starts_at": "2026-09-25T09:00:00Z",
        "ends_at": "2026-09-25T09:30:00Z",
        "client_request_key": str(uuid.uuid4()),
    }
    first = staff_client.post("/api/v1/appointments", body, content_type="application/json")
    assert first.status_code == 201
    changed = {key: value for key, value in body.items() if key != "contact_name"}
    changed["contact"] = first.json()["contact"]
    assert (
        staff_client.post(
            "/api/v1/appointments", changed, content_type="application/json"
        ).status_code
        == 409
    )
