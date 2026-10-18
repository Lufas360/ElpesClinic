import uuid
from datetime import datetime

import pytest

from apps.integrations import providers
from apps.integrations.errors import ProviderUnavailable
from apps.journey.models import ClinicService
from apps.scheduling.models import Appointment, Calendar, SyncState

pytestmark = pytest.mark.django_db


def test_calendars_list_is_built(staff_client):
    Calendar.objects.create(google_calendar_id="c@group", label="Clínica")

    assert [c["label"] for c in staff_client.get("/api/v1/calendars").json()] == ["Clínica"]


def test_agenda_needs_a_valid_range(staff_client):
    response = staff_client.get(
        "/api/v1/appointments", {"start": "2026-09-24T10:00:00Z", "end": "2026-09-24T09:00:00Z"}
    )

    assert response.status_code == 400
    assert "end" in response.json()["error"]["details"]


def test_booking_needs_a_request_key(staff_client, contact):
    response = staff_client.post(
        "/api/v1/appointments",
        {
            "contact": str(contact.id),
            "calendar": str(uuid.uuid4()),
            "starts_at": "2026-09-24T09:00:00Z",
            "ends_at": "2026-09-24T09:30:00Z",
        },
        content_type="application/json",
    )

    assert "client_request_key" in response.json()["error"]["details"]


@pytest.fixture
def booking_payload(contact):
    providers.reset()
    calendar = Calendar.objects.create(google_calendar_id="booking-test", label="Agenda Teste")
    service = ClinicService.objects.create(code="consulta-teste", label="Consulta Teste")
    yield {
        "contact": str(contact.id),
        "calendar": str(calendar.id),
        "service": str(service.id),
        "client_request_key": str(uuid.uuid4()),
        "starts_at": "2026-09-24T09:00:00Z",
        "ends_at": "2026-09-24T09:30:00Z",
    }
    providers.reset()


def test_booking_persists_and_agenda_survives_provider_reset(staff_client, staff, booking_payload):
    response = staff_client.post(
        "/api/v1/appointments", booking_payload, content_type="application/json"
    )

    assert response.status_code == 201
    data = response.json()
    appointment = Appointment.objects.get(pk=data["id"])
    assert str(appointment.contact_id) == booking_payload["contact"]
    assert str(appointment.calendar_id) == booking_payload["calendar"]
    assert str(appointment.service_id) == booking_payload["service"]
    assert appointment.created_by == staff
    assert appointment.sync_state == SyncState.SYNCED
    assert appointment.google_event_id
    assert appointment.google_etag
    assert data["contact_name"] == appointment.contact.display_name
    assert data["contact_source"] == appointment.contact.source
    assert data["contact_stage"] == appointment.contact.journey_card.stage
    assert datetime.fromisoformat(data["starts_at"]) == datetime.fromisoformat(
        booking_payload["starts_at"]
    )
    assert datetime.fromisoformat(data["ends_at"]) == datetime.fromisoformat(
        booking_payload["ends_at"]
    )
    providers.reset()

    agenda = staff_client.get(
        "/api/v1/appointments",
        {"start": "2026-09-24T00:00:00Z", "end": "2026-09-25T00:00:00Z"},
    )
    assert agenda.status_code == 200
    assert agenda.json() == [data]


def test_booking_retry_reuses_persisted_appointment(staff_client, booking_payload):
    first = staff_client.post(
        "/api/v1/appointments", booking_payload, content_type="application/json"
    )
    assert first.status_code == 201
    providers.reset()

    retry = staff_client.post(
        "/api/v1/appointments", booking_payload, content_type="application/json"
    )

    assert retry.status_code == 201
    assert retry.json() == first.json()
    assert Appointment.objects.count() == 1
    assert providers.calendar().events == {}


@pytest.mark.parametrize(
    "changed_field", ["contact", "calendar", "service", "starts_at", "ends_at"]
)
def test_booking_reused_key_with_changed_input_conflicts(
    staff_client, booking_payload, changed_field
):
    first = staff_client.post(
        "/api/v1/appointments", booking_payload, content_type="application/json"
    )
    assert first.status_code == 201
    changed = dict(booking_payload)
    changed[changed_field] = {
        "contact": str(uuid.uuid4()),
        "calendar": str(uuid.uuid4()),
        "service": None,
        "starts_at": "2026-09-24T09:05:00Z",
        "ends_at": "2026-09-24T09:40:00Z",
    }[changed_field]

    response = staff_client.post("/api/v1/appointments", changed, content_type="application/json")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"
    assert Appointment.objects.count() == 1


def test_inline_contact_booking_persists_and_retry_does_not_duplicate(
    staff_client, booking_payload
):
    from apps.contacts.models import Contact

    payload = dict(booking_payload)
    del payload["contact"]
    payload["contact_name"] = "Pessoa Ficticia"
    before = Contact.objects.count()
    first = staff_client.post("/api/v1/appointments", payload, content_type="application/json")
    assert first.status_code == 201
    retry = staff_client.post("/api/v1/appointments", payload, content_type="application/json")
    assert retry.status_code == 201
    assert retry.json() == first.json()
    assert Contact.objects.count() == before + 1
    assert Appointment.objects.get().contact.display_name == payload["contact_name"]

    # Identical names do not identify a contact across independent booking actions.
    payload["client_request_key"] = str(uuid.uuid4())
    second = staff_client.post("/api/v1/appointments", payload, content_type="application/json")
    assert second.status_code == 201
    assert second.json()["contact"] != first.json()["contact"]
    assert Contact.objects.count() == before + 2


def test_booking_inactive_calendar_is_not_found(staff_client, booking_payload):
    Calendar.objects.filter(pk=booking_payload["calendar"]).update(is_active=False)

    response = staff_client.post(
        "/api/v1/appointments", booking_payload, content_type="application/json"
    )

    assert response.status_code == 404
    assert Appointment.objects.count() == 0
    assert providers.calendar().events == {}


def test_unavailable_provider_keeps_pending_booking_and_retry_does_not_duplicate(
    staff_client, booking_payload, monkeypatch
):
    provider = providers.calendar()
    create_event = provider.create_event

    def ambiguous_create(**kwargs):
        create_event(**kwargs)
        raise ProviderUnavailable()

    monkeypatch.setattr(provider, "create_event", ambiguous_create)
    response = staff_client.post(
        "/api/v1/appointments", booking_payload, content_type="application/json"
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "provider_unavailable"
    appointment = Appointment.objects.get(client_request_key=booking_payload["client_request_key"])
    assert appointment.sync_state == SyncState.PENDING
    monkeypatch.setattr(provider, "create_event", create_event)

    retry = staff_client.post(
        "/api/v1/appointments", booking_payload, content_type="application/json"
    )

    assert retry.status_code == 201
    assert retry.json()["sync_state"] == SyncState.SYNCED
    assert Appointment.objects.get().sync_error is None
    assert Appointment.objects.count() == 1
    assert Appointment.objects.get().id == appointment.id
    assert sum(len(events) for events in provider.events.values()) == 1


@pytest.mark.parametrize("method", ["get", "post"])
def test_agenda_requires_authentication(client, booking_payload, method):
    payload = (
        booking_payload
        if method == "post"
        else {"start": "2026-09-24T00:00:00Z", "end": "2026-09-25T00:00:00Z"}
    )
    response = getattr(client, method)(
        "/api/v1/appointments", payload, content_type="application/json"
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"
    assert Appointment.objects.count() == 0


@pytest.fixture
def appointment(contact, staff):
    from datetime import UTC, datetime, timedelta

    from apps.scheduling.models import Appointment

    start = datetime(2026, 9, 24, 9, 0, tzinfo=UTC)
    return Appointment.objects.create(
        calendar=Calendar.objects.create(google_calendar_id="c2", label="Clínica"),
        contact=contact,
        created_by=staff,
        starts_at=start,
        ends_at=start + timedelta(minutes=30),
        client_request_key=uuid.uuid4(),
    )


@pytest.mark.parametrize(
    ("action", "body"),
    [
        (
            "reschedule",
            {"version": 1, "starts_at": "2026-09-25T09:00:00Z", "ends_at": "2026-09-25T09:30:00Z"},
        ),
        ("cancel", {"version": 1, "reason": "Pedido do contacto"}),
        ("attendance", {"version": 1, "attended": True}),
    ],
)
def test_unbuilt_appointment_changes_answer_501(staff_client, appointment, action, body):
    response = staff_client.post(
        f"/api/v1/appointments/{appointment.id}/{action}", body, content_type="application/json"
    )

    assert response.status_code == 501


@pytest.mark.parametrize(
    ("action", "body", "field"),
    [
        (
            "reschedule",
            {"version": 1, "starts_at": "2026-09-25T10:00:00Z", "ends_at": "2026-09-25T09:00:00Z"},
            "ends_at",
        ),
        ("cancel", {}, "version"),
        ("attendance", {"version": 1}, "attended"),
    ],
)
def test_appointment_changes_validate_their_input(staff_client, appointment, action, body, field):
    response = staff_client.post(
        f"/api/v1/appointments/{appointment.id}/{action}", body, content_type="application/json"
    )

    assert response.status_code == 400
    assert field in response.json()["error"]["details"]
