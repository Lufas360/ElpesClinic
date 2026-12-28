import uuid
from datetime import UTC, datetime
from unittest.mock import patch

import pytest
import time_machine
from django.contrib.auth import get_user_model
from django.db import transaction

from apps.accounts.models import GoogleCalendarConnection
from apps.contacts.models import Contact
from apps.core.tests.races import finish, in_thread, is_blocked
from apps.integrations import providers
from apps.integrations.calendar import FakeCalendar
from apps.integrations.errors import ProviderUnavailable
from apps.journey.models import ClinicService, JourneyCard
from apps.scheduling.models import Appointment, AppointmentHistory, Calendar
from apps.scheduling.services import (
    cancel_appointment,
    export_backend_appointment,
    record_attendance,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def provider(monkeypatch):
    fake = FakeCalendar()
    monkeypatch.setattr(providers, "calendar", lambda: fake)
    return fake


@pytest.fixture
def booking(contact):
    calendar = Calendar.objects.create(google_calendar_id="booking-test", label="Clínica Teste")
    service = ClinicService.objects.create(code="avaliacao", label="Avaliação")
    return {
        "contact": str(contact.id),
        "calendar": str(calendar.id),
        "service": str(service.id),
        "starts_at": "2026-09-25T10:00:00+01:00",
        "ends_at": "2026-09-25T10:30:00+01:00",
        "client_request_key": str(uuid.uuid4()),
    }


def post(client, body):
    return client.post("/api/v1/appointments", body, content_type="application/json")


def test_booking_confirms_once(staff_client, staff, booking, provider):
    first = post(staff_client, booking)
    assert first.status_code == 201
    retry = post(staff_client, booking)
    assert retry.status_code in (200, 201)
    assert retry.json()["id"] == first.json()["id"]
    row = Appointment.objects.get()
    event = next(iter(provider.events["booking-test"].values()))
    assert (row.sync_state, row.google_event_id, row.google_etag) == (
        "SYNCED",
        event.event_id,
        event.etag,
    )
    assert (row.contact_id, row.calendar_id, row.service_id) == tuple(
        uuid.UUID(booking[key]) for key in ("contact", "calendar", "service")
    )
    assert row.created_by == staff and row.client_request_key == uuid.UUID(
        booking["client_request_key"]
    )
    assert row.starts_at == datetime(2026, 9, 25, 9, tzinfo=UTC)
    assert first.json()["sync_state"] == "SYNCED"
    assert row.history.get().event_type == "CREATED"
    assert AppointmentHistory.objects.count() == len(provider.events["booking-test"]) == 1


def test_booking_labels_the_connected_booker_in_the_google_event(
    staff_client, staff, booking, provider, monkeypatch
):
    GoogleCalendarConnection.objects.create(
        user=staff,
        google_subject="fictional-staff-subject",
        account_email="booker@example.invalid",
        refresh_token="fictional-refresh",
        scopes="calendar.events",
    )
    provider.list_calendars = lambda: [
        {"id": "primary-staff", "primary": True, "accessRole": "owner"}
    ]
    monkeypatch.setattr(providers, "calendar_for_connection", lambda connection: provider)

    response = post(staff_client, booking)

    assert response.status_code == 201
    row = Appointment.objects.get()
    assert row.calendar_id is None
    assert row.personal_connection.user_id == staff.id
    assert row.personal_google_calendar_id == "primary-staff"
    assert row.google_subject_at_booking == "fictional-staff-subject"
    event = next(iter(provider.events["primary-staff"].values()))
    assert event.description == "Marcada por: booker@example.invalid"
    assert post(staff_client, booking).json()["id"] == str(row.id)
    assert len(provider.events["primary-staff"]) == 1
    connection = row.personal_connection
    connection.state = GoogleCalendarConnection.State.RECONNECT_REQUIRED
    connection.google_subject = "fictional-different-subject"
    connection.save(update_fields=["state", "google_subject"])
    assert post(staff_client, booking).json()["id"] == str(row.id)


def test_personal_booking_recovers_uncertain_create_without_duplicate(
    staff_client, staff, booking, provider, monkeypatch
):
    GoogleCalendarConnection.objects.create(
        user=staff,
        google_subject="fictional-owner",
        account_email="owner@example.invalid",
        refresh_token="fictional-refresh",
        scopes="calendar.events",
    )
    provider.list_calendars = lambda: [
        {"id": "primary-staff", "primary": True, "accessRole": "owner"}
    ]
    monkeypatch.setattr(providers, "calendar_for_connection", lambda connection: provider)
    create = provider.create_event

    def create_then_timeout(**kwargs):
        create(**kwargs)
        raise ProviderUnavailable("timeout")

    monkeypatch.setattr(provider, "create_event", create_then_timeout)
    assert post(
        staff_client, {key: value for key, value in booking.items() if key != "calendar"}
    ).status_code in (202, 400, 502, 503)
    row = Appointment.objects.get()
    assert row.sync_state == "FAILED"
    monkeypatch.setattr(provider, "create_event", create)
    response = staff_client.post(
        f"/api/v1/appointments/{row.id}/retry",
        {"version": row.version},
        content_type="application/json",
    )
    assert response.status_code == 200
    assert response.json()["id"] == str(row.id)
    assert len(provider.events["primary-staff"]) == AppointmentHistory.objects.count() == 1


def test_booking_does_not_use_another_staff_members_google_email(staff_client, booking, provider):
    other = get_user_model().objects.create_user(username="outra-equipa")
    GoogleCalendarConnection.objects.create(
        user=other,
        google_subject="fictional-other-subject",
        account_email="other@example.invalid",
        refresh_token="fictional-refresh",
        scopes="calendar.events",
    )

    response = post(staff_client, booking)

    assert response.status_code == 201
    event = next(iter(provider.events["booking-test"].values()))
    assert event.description == ""


@pytest.mark.parametrize("field", ["starts_at", "contact", "calendar", "service"])
def test_reused_key_cannot_change_payload(staff_client, booking, provider, field):
    assert post(staff_client, booking).status_code == 201
    changed = {
        **booking,
        field: "2026-09-25T09:15:00Z" if field == "starts_at" else str(uuid.uuid4()),
    }
    assert post(staff_client, changed).status_code == 409
    assert Appointment.objects.count() == len(provider.events["booking-test"]) == 1


def test_reused_key_cannot_be_claimed_by_another_actor(staff_client, booking, provider):
    assert post(staff_client, booking).status_code == 201
    staff_client.force_login(get_user_model().objects.create_user(username="other-test"))
    assert post(staff_client, booking).status_code == 409
    assert AppointmentHistory.objects.count() == 1


@pytest.mark.parametrize("inactive", ["calendar", "service", "contact"])
def test_booking_rejects_inactive_choices(staff_client, booking, provider, inactive):
    if inactive == "contact":
        from apps.contacts.models import Contact

        Contact.objects.filter(id=booking[inactive]).update(
            archived_at=datetime(2026, 9, 24, tzinfo=UTC)
        )
    else:
        model = Calendar if inactive == "calendar" else ClinicService
        model.objects.filter(id=booking[inactive]).update(is_active=False)
    assert post(staff_client, booking).status_code in (400, 404)
    assert Appointment.objects.count() == 0 and provider.events == {}


def test_booking_refuses_an_overlapping_slot(staff_client, booking, provider):
    assert post(staff_client, booking).status_code == 201
    overlap = {
        **booking,
        "client_request_key": str(uuid.uuid4()),
        "starts_at": "2026-09-25T09:15:00Z",
    }
    assert post(staff_client, overlap).status_code == 409
    assert Appointment.objects.count() == len(provider.events["booking-test"]) == 1


def test_ambiguous_failure_is_retryable(staff_client, booking, provider, monkeypatch):
    create = provider.create_event

    def create_then_timeout(**kwargs):
        create(**kwargs)
        raise ProviderUnavailable("timeout")

    monkeypatch.setattr(provider, "create_event", create_then_timeout)
    response = post(staff_client, booking)
    assert response.status_code in (202, 400, 502, 503)
    pending = Appointment.objects.get()
    assert pending.sync_state in ("PENDING", "FAILED")
    monkeypatch.setattr(provider, "create_event", create)
    retry = post(staff_client, booking)
    assert retry.status_code in (200, 201)
    assert retry.json()["id"] == str(pending.id)
    pending.refresh_from_db()
    assert pending.sync_state == "SYNCED"
    assert Appointment.objects.count() == AppointmentHistory.objects.count() == 1
    assert len(provider.events["booking-test"]) == 1


@pytest.mark.parametrize("end", ["invalid", "2026-09-25T08:00:00Z", "2026-09-25T09:00:00Z"])
def test_invalid_booking_range_is_400(staff_client, booking, provider, end):
    response = post(staff_client, {**booking, "ends_at": end})
    assert response.status_code == 400
    assert "ends_at" in response.json()["error"]["details"]
    assert Appointment.objects.count() == 0 and provider.events == {}


def test_booking_moves_first_consultation_once(staff_client, booking, provider, contact):
    assert post(staff_client, booking).status_code == 201
    contact.journey_card.refresh_from_db()
    assert contact.journey_card.stage == "PRIMEIRA_CONSULTA_MARCADA"
    assert Appointment.objects.get().is_first_consultation
    assert contact.journey_card.history.get().appointment_id == Appointment.objects.get().id
    assert post(staff_client, booking).status_code == 201
    assert contact.journey_card.history.count() == 1


@pytest.fixture
def next_one(booking):
    return {
        **booking,
        "starts_at": "2026-09-28T10:00:00+01:00",
        "ends_at": "2026-09-28T10:30:00+01:00",
        "client_request_key": str(uuid.uuid4()),
    }


def test_a_booking_after_a_cancelled_one_is_the_first_and_no_new_step(
    staff_client, staff, booking, next_one, provider, contact
):
    assert post(staff_client, booking).status_code == 201
    cancelled = Appointment.objects.get()
    cancel_appointment(appointment=cancelled, expected_version=1, actor=staff)

    assert post(staff_client, next_one).json()["is_first_consultation"]

    (step,) = contact.journey_card.history.all()  # the card was there already
    assert (step.to_stage, step.appointment) == ("PRIMEIRA_CONSULTA_MARCADA", cancelled)


def test_a_booking_google_refused_is_not_the_first_consultation(
    staff_client, booking, next_one, provider, contact
):
    """The next one is, also when the refused one is sent again later."""
    with patch.object(provider, "create_event", side_effect=ProviderUnavailable()):
        assert post(staff_client, booking).status_code >= 400
    assert not Appointment.objects.get().is_first_consultation

    assert post(staff_client, next_one).status_code == 201
    assert post(staff_client, booking).status_code == 201

    first = Appointment.objects.get(is_first_consultation=True)
    assert str(first.client_request_key) == next_one["client_request_key"]
    (step,) = contact.journey_card.history.all()
    assert (step.to_stage, step.appointment) == ("PRIMEIRA_CONSULTA_MARCADA", first)


def export(client, appointment, calendar):
    return client.post(
        f"/api/v1/appointments/{appointment.id}/reconciliation/export",
        {"version": appointment.version, "target_calendar": str(calendar)},
        content_type="application/json",
    )


def test_a_booking_that_reached_google_by_export_is_the_first_consultation(
    staff_client, staff, booking, provider, contact
):
    with patch.object(provider, "create_event", side_effect=ProviderUnavailable()):
        assert post(staff_client, booking).status_code >= 400

    exported = export(staff_client, Appointment.objects.get(), booking["calendar"]).json()
    again = post(staff_client, booking).json()

    assert exported["is_first_consultation"] and again["is_first_consultation"]
    (step,) = contact.journey_card.history.all()
    assert (step.to_stage, step.actor) == ("PRIMEIRA_CONSULTA_MARCADA", staff)
    with time_machine.travel(datetime(2026, 9, 25, 10, tzinfo=UTC), tick=False):
        record_attendance(
            appointment=Appointment.objects.get(),
            attended=True,
            expected_version=exported["version"],
            actor=staff,
        )
    contact.journey_card.refresh_from_db()
    assert contact.journey_card.stage == "REALIZADA"


def test_exporting_what_google_had_already_marks_nothing(
    staff_client, staff, booking, provider, contact
):
    """An event imported from a calendar the clinic no longer uses."""
    old = Calendar.objects.create(google_calendar_id="old", label="Antiga", is_active=False)
    imported = Appointment.objects.create(
        contact=contact,
        calendar=old,
        created_by=staff,
        starts_at=booking["starts_at"],
        ends_at=booking["ends_at"],
        sync_state="SYNCED",
        google_event_id="fictional-imported-event",
        client_request_key=uuid.uuid4(),
    )

    exported = export(staff_client, imported, booking["calendar"]).json()

    assert (exported["calendar"], exported["is_first_consultation"]) == (booking["calendar"], False)
    assert not contact.journey_card.history.exists()


@pytest.mark.django_db(transaction=True)
def test_an_export_waits_for_the_contact_before_it_holds_the_appointment(
    staff, booking, provider, contact
):
    """As a booking does. Another one of theirs may be about to become the first consultation."""
    row = Appointment.objects.create(
        contact=contact,
        calendar_id=booking["calendar"],
        created_by=staff,
        starts_at=datetime(2026, 9, 25, 9, tzinfo=UTC),
        ends_at=datetime(2026, 9, 25, 10, tzinfo=UTC),
        sync_state="FAILED",
        client_request_key=uuid.uuid4(),
    )

    with transaction.atomic():
        Contact.objects.select_for_update().get(id=contact.id)
        thread, pid, outcome = in_thread(
            lambda: export_backend_appointment(
                appointment_id=row.id,
                expected_version=1,
                target_calendar_id=row.calendar_id,
                actor=staff,
            )
        )
        assert is_blocked(pid)
        assert Appointment.objects.select_for_update(nowait=True).get(id=row.id)

    finish(thread)
    assert outcome[0].is_first_consultation


@pytest.mark.parametrize("outcome", ["ATTENDED", "NO_SHOW"])
def test_someone_who_had_a_consultation_before_books_no_first_one(
    staff_client, staff, booking, provider, contact, outcome
):
    """That one was written in Google and imported, so their card never moved."""
    Appointment.objects.create(
        contact=contact,
        calendar_id=booking["calendar"],
        created_by=staff,
        starts_at=datetime(2026, 9, 1, 9, tzinfo=UTC),
        ends_at=datetime(2026, 9, 1, 10, tzinfo=UTC),
        state=outcome,
        sync_state="SYNCED",
        google_event_id="fictional-imported-event",
        client_request_key=uuid.uuid4(),
    )

    assert post(staff_client, booking).status_code == 201

    assert not Appointment.objects.filter(is_first_consultation=True).exists()
    contact.journey_card.refresh_from_db()
    assert contact.journey_card.stage == "NOVO_CONTACTO"


def test_withdrawn_contact_booking_is_not_a_first_consultation(
    staff_client, booking, provider, contact
):
    JourneyCard.objects.filter(contact=contact).update(stage="DESISTIU")
    assert post(staff_client, booking).status_code == 201
    assert not Appointment.objects.get().is_first_consultation


@pytest.mark.django_db(transaction=True)
def test_attempt_is_committed_before_provider_write(staff_client, booking, provider, monkeypatch):
    from django.db import connections

    create = provider.create_event

    def inspect_then_create(**kwargs):
        import psycopg

        with (
            psycopg.connect(**connections["default"].get_connection_params()) as observer,
            observer.cursor() as cursor,
        ):
            cursor.execute(
                "SELECT count(*) FROM scheduling_appointment WHERE client_request_key = %s",
                [booking["client_request_key"]],
            )
            assert cursor.fetchone()[0] == 1
        return create(**kwargs)

    monkeypatch.setattr(provider, "create_event", inspect_then_create)
    assert post(staff_client, booking).status_code == 201


def test_recover_after_local_finalize_failure(staff_client, booking, provider, monkeypatch):
    from apps.scheduling import services

    original = services._history

    def fail(*args, **kwargs):
        raise RuntimeError("finalize failed")

    monkeypatch.setattr(services, "_history", fail)
    assert post(staff_client, booking).status_code == 500
    assert Appointment.objects.count() == 1
    monkeypatch.setattr(services, "_history", original)
    assert post(staff_client, booking).status_code == 201
    assert AppointmentHistory.objects.count() == len(provider.events["booking-test"]) == 1


def test_failed_retry_rechecks_new_external_conflicts(staff_client, booking, provider, monkeypatch):
    from apps.integrations.calendar import EventDraft
    from apps.integrations.errors import ProviderRejected

    create = provider.create_event

    def fail(**kwargs):
        raise ProviderRejected()

    monkeypatch.setattr(provider, "create_event", fail)
    assert post(staff_client, booking).status_code == 400
    monkeypatch.setattr(provider, "create_event", create)
    create(
        calendar_id="booking-test",
        request_key=uuid.uuid4(),
        draft=EventDraft(
            "Ocupado", datetime(2026, 9, 25, 9, tzinfo=UTC), datetime(2026, 9, 25, 10, tzinfo=UTC)
        ),
    )
    assert post(staff_client, booking).status_code == 409
    assert len(provider.events["booking-test"]) == 1
