import uuid
from datetime import UTC, datetime, timedelta

import pytest

from apps.contacts.models import Contact
from apps.integrations import providers
from apps.integrations.calendar import EventDraft, FakeCalendar
from apps.journey.models import ClinicService
from apps.scheduling.models import Appointment, Calendar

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
        (
            "post",
            "/api/v1/appointments",
            {
                "contact": "{contact}",
                "calendar": "{calendar}",
                "client_request_key": "{key}",
                "starts_at": "2026-09-24T10:00:00+01:00",
                "ends_at": "2026-09-24T10:30:00+01:00",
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
    start = datetime(2026, 9, 24, 9, 0, tzinfo=UTC)
    return Appointment.objects.create(
        calendar=Calendar.objects.create(google_calendar_id="c2", label="Clínica"),
        contact=contact,
        created_by=staff,
        starts_at=start,
        ends_at=start + timedelta(minutes=30),
        client_request_key=uuid.uuid4(),
    )


RANGE = {"start": "2026-09-24T10:00:00+01:00", "end": "2026-09-24T11:00:00+01:00"}


def test_agenda_returns_only_overlaps_in_stable_time_order(staff_client, appointment):
    expected = []
    for offset, duration in [(30, 30), (-60, 90), (-30, 30), (60, 30)]:
        row = Appointment.objects.create(
            contact=appointment.contact,
            calendar=appointment.calendar,
            created_by=appointment.created_by,
            client_request_key=uuid.uuid4(),
            starts_at=appointment.starts_at + timedelta(minutes=offset),
            ends_at=appointment.starts_at + timedelta(minutes=offset + duration),
        )
        if offset in (30, -60):
            expected.append(row)
    response = staff_client.get("/api/v1/appointments", RANGE)

    assert response.status_code == 200
    assert [row["id"] for row in response.json()] == [
        str(expected[1].id),
        str(appointment.id),
        str(expected[0].id),
    ]
    assert response.json()[1]["contact_name"] == appointment.contact.display_name
    assert (
        staff_client.get(
            "/api/v1/appointments",
            {
                "start": "2026-09-25T09:00:00Z",
                "end": "2026-09-25T10:00:00Z",
            },
        ).json()
        == []
    )


@pytest.mark.parametrize("path", ["/appointments", "/calendar-events", "/agenda/options"])
def test_agenda_reads_require_staff(client, path):
    response = client.get(f"/api/v1{path}", RANGE)

    assert response.status_code == 401
    assert "code" in response.json()["error"]


@pytest.mark.parametrize("path", ["/appointments", "/calendar-events"])
@pytest.mark.parametrize(
    "query",
    [
        {},
        {"start": "invalid", "end": "invalid"},
        {
            "start": "2026-09-24T09:00:00Z",
            "end": "2026-09-24T09:00:00Z",
        },
    ],
)
def test_agenda_range_errors_are_shared(staff_client, path, query):
    response = staff_client.get(f"/api/v1{path}", query)

    assert response.status_code == 400
    assert response.json()["error"]["details"]


@pytest.mark.parametrize("mode", ["fake", "live"])
def test_booking_choices_only_include_active_records(staff_client, contact, settings, mode):
    settings.INTEGRATIONS = mode
    calendar = Calendar.objects.create(google_calendar_id="choices", label="Clínica Teste")
    Calendar.objects.create(google_calendar_id="inactive", label="Antigo", is_active=False)
    service = ClinicService.objects.create(code="avaliacao", label="Avaliação")
    ClinicService.objects.create(code="antigo", label="Antigo", is_active=False)
    now = datetime(2026, 9, 24, 9, tzinfo=UTC)
    for values in [
        {"archived_at": now},
        {"merged_into": contact},
        {
            "anonymized_at": now,
            "display_name": "Contacto anonimizado",
        },
    ]:
        Contact.objects.create(source="MANUAL", **{"display_name": "Contacto Teste", **values})
    response = staff_client.get("/api/v1/agenda/options")

    assert response.status_code == 200
    body = response.json()
    assert [row["id"] for row in body["calendars"]] == [str(calendar.id)]
    assert body["contacts"] == [{"id": str(contact.id), "display_name": contact.display_name}]
    assert body["services"] == [{"id": str(service.id), "label": service.label}]
    assert body["integrations"] == mode


def test_external_events_are_read_only_and_linked_events_are_not_duplicated(
    staff_client,
    appointment,
    monkeypatch,
):
    provider = FakeCalendar()
    monkeypatch.setattr(providers, "calendar", lambda: provider)
    calendar_id = appointment.calendar.google_calendar_id
    draft = EventDraft("Evento Teste", appointment.starts_at, appointment.ends_at)
    linked = provider.create_event(calendar_id=calendar_id, request_key=uuid.uuid4(), draft=draft)
    external = provider.create_event(calendar_id=calendar_id, request_key=uuid.uuid4(), draft=draft)
    appointment.google_event_id = linked.event_id
    appointment.save(update_fields=["google_event_id"])
    before = Appointment.objects.count()

    for _ in range(2):
        response = staff_client.get("/api/v1/calendar-events", RANGE)
        assert response.status_code == 200
        assert response.json() == [
            {
                "calendar": str(appointment.calendar_id),
                "id": external.event_id,
                "title": "Evento Teste",
                "starts_at": "2026-09-24T10:00:00+01:00",
                "ends_at": "2026-09-24T10:30:00+01:00",
            }
        ]
    assert Appointment.objects.count() == before
    assert [row["id"] for row in staff_client.get("/api/v1/appointments", RANGE).json()] == [
        str(appointment.id)
    ]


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


def test_contact_appointments_are_scoped_and_ordered(appointment):
    from apps.scheduling.selectors import contact_appointments

    earlier = Appointment.objects.get(id=appointment.id)
    earlier.pk = None
    earlier.client_request_key = uuid.uuid4()
    earlier.starts_at -= timedelta(days=1)
    earlier.ends_at -= timedelta(days=1)
    earlier.save()
    other = Contact.objects.create(display_name="Outro Teste", source="MANUAL")
    unrelated = Appointment.objects.get(id=appointment.id)
    unrelated.pk = None
    unrelated.contact = other
    unrelated.client_request_key = uuid.uuid4()
    unrelated.save()
    assert list(contact_appointments(contact_id=appointment.contact_id)) == [earlier, appointment]
    assert list(contact_appointments(contact_id=uuid.uuid4())) == []
