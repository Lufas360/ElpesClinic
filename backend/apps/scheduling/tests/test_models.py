import uuid
from datetime import UTC, datetime, timedelta

import pytest
from django.contrib.auth import get_user_model
from django.db import DatabaseError, IntegrityError, transaction

from apps.contacts.models import Contact
from apps.journey.models import JourneyCard, StageHistory
from apps.scheduling.models import (
    Appointment,
    AppointmentHistory,
    AppointmentState,
    Calendar,
    NotificationJob,
)

pytestmark = pytest.mark.django_db
START = datetime(2026, 9, 24, 9, 0, tzinfo=UTC)  # R-TIME reference date


@pytest.fixture
def setup():
    return {
        "calendar": Calendar.objects.create(google_calendar_id="clinica@group", label="Clínica"),
        "contact": Contact.objects.create(display_name="Marta Teste", source="MANUAL"),
        "staff": get_user_model().objects.create_user(username="rececao"),
    }


def book(setup, **fields):
    values = {
        "calendar": setup["calendar"],
        "contact": setup["contact"],
        "created_by": setup["staff"],
        "starts_at": START,
        "ends_at": START + timedelta(minutes=30),
        "client_request_key": uuid.uuid4(),
    }
    return Appointment.objects.create(**{**values, **fields})


def test_appointment_states_are_the_five_from_rf_11():
    assert [label for _, label in AppointmentState.choices] == [
        "Confirmado",
        "Cancelado",
        "Compareceu",
        "Não compareceu",
        "Expirado",
    ]


def test_new_appointment_is_confirmed_pending_sync_in_lisbon(setup):
    appointment = book(setup)

    assert (appointment.state, appointment.sync_state) == ("CONFIRMED", "PENDING")
    assert appointment.time_zone == "Europe/Lisbon"


@pytest.mark.parametrize("minutes", [0, -30])
def test_appointment_must_end_after_it_starts(setup, minutes):
    with pytest.raises(IntegrityError):
        book(setup, ends_at=START + timedelta(minutes=minutes))


def test_retrying_with_the_same_request_key_is_rejected(setup):
    key = uuid.uuid4()
    book(setup, client_request_key=key)

    with pytest.raises(IntegrityError):
        book(setup, client_request_key=key)


def test_a_google_event_maps_to_one_appointment_per_calendar(setup):
    book(setup, google_event_id="evt-1")

    with pytest.raises(IntegrityError):
        book(setup, google_event_id="evt-1")


def test_synced_requires_a_google_event(setup):
    with pytest.raises(IntegrityError):
        book(setup, sync_state="SYNCED")


def test_one_live_first_consultation_per_contact(setup):
    book(setup, is_first_consultation=True, state="CANCELLED")
    book(setup, is_first_consultation=True)

    with pytest.raises(IntegrityError):
        book(setup, is_first_consultation=True)


def test_history_is_append_only_and_versioned(setup):
    appointment = book(setup)

    def snapshot(version):
        return AppointmentHistory.objects.create(
            appointment=appointment,
            appointment_version=version,
            event_type="CREATED",
            starts_at=appointment.starts_at,
            ends_at=appointment.ends_at,
            state="CONFIRMED",
            occurred_at=START,
        )

    entry = snapshot(1)
    with pytest.raises(ValueError):
        entry.save()
    with pytest.raises(ValueError):
        entry.delete()
    for write in (lambda rows: rows.update(reason="x"), lambda rows: rows.delete()):
        with transaction.atomic(), pytest.raises(DatabaseError, match="append-only"):
            write(AppointmentHistory.objects.filter(id=entry.id))
    with pytest.raises(IntegrityError):
        snapshot(1)


def test_only_one_scheduled_job_per_kind(setup):
    appointment = book(setup)
    job = {"appointment": appointment, "kind": "CONFIRMATION", "due_at": START}
    NotificationJob.objects.create(appointment_version=1, **job)

    with transaction.atomic(), pytest.raises(IntegrityError):
        NotificationJob.objects.create(appointment_version=2, **job)
    with pytest.raises(IntegrityError):
        NotificationJob.objects.create(appointment_version=1, state="SUPERSEDED", **job)


def test_attendance_stage_change_must_name_the_appointment(setup):
    card = JourneyCard.objects.create(contact=setup["contact"])

    with transaction.atomic(), pytest.raises(IntegrityError):
        StageHistory.objects.create(
            card=card, card_version=2, to_stage="REALIZADA", source="ATTENDANCE"
        )
    StageHistory.objects.create(
        card=card,
        card_version=2,
        to_stage="REALIZADA",
        source="ATTENDANCE",
        appointment=book(setup, is_first_consultation=True),
    )
