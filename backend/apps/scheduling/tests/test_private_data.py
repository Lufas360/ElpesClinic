"""The Agenda shows names and never reads a citizen card number (RNF-09); fictional data."""

import uuid
from datetime import timedelta

import pytest
from django.utils import timezone

from apps.contacts.tests.private import citizen_card_unread
from apps.integrations import providers
from apps.integrations.calendar import EventDraft, FakeCalendar
from apps.scheduling.models import Appointment, Calendar

pytestmark = pytest.mark.django_db


def test_nothing_on_the_agenda_reads_a_citizen_card(staff_client, staff, contact, monkeypatch):
    calendar = Calendar.objects.create(google_calendar_id="c@example.invalid", label="Clínica")
    google = FakeCalendar()
    monkeypatch.setattr(providers, "calendar", lambda: google)
    now, hour = timezone.now(), timedelta(hours=1)
    today = {"start": now, "end": now + timedelta(days=1)}
    # The second is next week here, and Google already has it today.
    for here, in_google in ((now, now), (now + timedelta(days=7), now + 2 * hour)):
        event = google.create_event(
            calendar_id=calendar.google_calendar_id,
            request_key=uuid.uuid4(),
            draft=EventDraft("Consulta de teste", in_google, in_google + hour),
        )
        Appointment.objects.create(
            calendar=calendar,
            contact=contact,
            created_by=staff,
            starts_at=here,
            ends_at=here + hour,
            client_request_key=uuid.uuid4(),
            google_event_id=event.event_id,
        )
    booking = {
        "contact": str(contact.id),
        "calendar": str(calendar.id),
        "starts_at": now + timedelta(days=2),
        "ends_at": now + timedelta(days=2, hours=1),
        "client_request_key": str(uuid.uuid4()),
    }

    with citizen_card_unread():
        options = staff_client.get("/api/v1/agenda/options").json()
        shown = staff_client.get("/api/v1/appointments", today).json()
        compared = staff_client.get("/api/v1/appointments/reconciliation", today).json()
        booked = staff_client.post("/api/v1/appointments", booking, content_type="application/json")

    assert [row["display_name"] for row in options["contacts"]] == ["Ana Teste"]
    assert [row["contact_name"] for row in shown] == ["Ana Teste"]
    assert len(compared["items"]) == 2
    assert booked.status_code == 201
