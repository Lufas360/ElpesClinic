import uuid

import pytest

from apps.scheduling.models import Calendar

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


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("get", "/api/v1/appointments?start=2026-09-24T00:00:00Z&end=2026-09-25T00:00:00Z", None),
        (
            "post",
            "/api/v1/appointments",
            {
                "contact": "{contact}",
                "calendar": "{calendar}",
                "client_request_key": "{key}",
                "starts_at": "2026-09-24T09:00:00Z",
                "ends_at": "2026-09-24T09:30:00Z",
            },
        ),
    ],
)
def test_unbuilt_agenda_operations_answer_501(staff_client, contact, method, path, body):
    values = {"contact": str(contact.id), "calendar": str(uuid.uuid4()), "key": str(uuid.uuid4())}
    body = {k: v.format(**values) for k, v in body.items()} if body else None

    assert (
        getattr(staff_client, method)(path, body, content_type="application/json").status_code
        == 501
    )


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
