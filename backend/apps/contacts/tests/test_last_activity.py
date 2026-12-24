"""One "última atividade" for every page and for retention (RF-03, RGPD §3.1)."""

import uuid
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
import time_machine

from apps.contacts.models import Contact
from apps.contacts.selectors import withdrawn_contacts_due_for_anonymization
from apps.contacts.services import record_consent
from apps.integrations import providers
from apps.integrations.calendar import EventDraft, FakeCalendar
from apps.journey.models import ClinicService, FollowUp, JourneyCard, StageHistory
from apps.journey.services import (
    add_note,
    assign_owner,
    complete_follow_up,
    create_follow_up,
    create_system_follow_up,
    move_card,
    set_service_of_interest,
)
from apps.messaging.models import ChannelAccount, ChannelIdentity, Conversation
from apps.messaging.services import link_identity, unlink_identity
from apps.scheduling.models import Appointment, AppointmentHistory, Calendar
from apps.scheduling.services import (
    book_appointment,
    cancel_appointment,
    expire_past_appointments,
    export_backend_appointment,
    import_google_event,
    record_attendance,
    reschedule_appointment,
    sync_calendar,
)

pytestmark = pytest.mark.django_db
NOW = datetime(2026, 9, 24, 9, 0, tzinfo=UTC)  # R-TIME reference date
LONG_AGO = NOW - timedelta(days=400)


@pytest.fixture
def old_contact(contact):
    Contact.objects.filter(id=contact.id).update(last_activity_at=LONG_AGO)
    contact.refresh_from_db()
    return contact


def conversation(contact, last_message_at, provider="WHATSAPP"):
    account = ChannelAccount.objects.create(
        provider=provider, external_account_id=f"activity-{provider}", label=provider
    )
    identity = ChannelIdentity.objects.create(
        channel_account=account,
        external_identity_id="351910000099",
        contact=contact,
        link_state="LINKED" if contact else "UNLINKED",
    )
    Conversation.objects.create(channel_identity=identity, last_message_at=last_message_at)
    return identity


def appointment_change(contact, staff, occurred_at):
    """An appointment months ahead whose last change happened at `occurred_at`."""
    calendar = Calendar.objects.create(google_calendar_id="a@example.invalid", label="Clínica")
    starts_at = NOW + timedelta(days=90)
    appointment = Appointment.objects.create(
        calendar=calendar,
        contact=contact,
        created_by=staff,
        starts_at=starts_at,
        ends_at=starts_at + timedelta(minutes=45),
        client_request_key=uuid.uuid4(),
    )
    AppointmentHistory.objects.create(
        appointment=appointment,
        appointment_version=1,
        event_type="CREATED",
        starts_at=appointment.starts_at,
        ends_at=appointment.ends_at,
        state="CONFIRMED",
        actor=staff,
        occurred_at=occurred_at,
    )


def shown(client, contact):
    """What each page shows; they must agree."""
    (listed,) = client.get("/api/v1/contacts").json()["results"]
    record = client.get(f"/api/v1/contacts/{contact.id}").json()
    (card,) = client.get("/api/v1/journey/board").json()
    (value,) = {row["last_activity_at"] for row in (listed, record, card)}
    return datetime.fromisoformat(value)


def test_without_anything_new_it_is_the_stored_date(staff_client, old_contact):
    assert shown(staff_client, old_contact) == LONG_AGO


def test_the_latest_of_messages_and_appointment_changes_counts(staff_client, staff, old_contact):
    conversation(old_contact, NOW - timedelta(days=9))
    assert shown(staff_client, old_contact) == NOW - timedelta(days=9)

    conversation(old_contact, NOW - timedelta(days=3), provider="INSTAGRAM")
    assert shown(staff_client, old_contact) == NOW - timedelta(days=3)

    appointment_change(old_contact, staff, NOW - timedelta(days=1))
    assert shown(staff_client, old_contact) == NOW - timedelta(days=1)


def test_a_conversation_counts_only_while_it_is_linked(staff_client, staff, old_contact):
    identity = conversation(None, NOW - timedelta(days=2))
    assert shown(staff_client, old_contact) == LONG_AGO

    identity = link_identity(
        identity=identity, contact_id=old_contact.id, expected_version=1, actor=staff
    )
    assert shown(staff_client, old_contact) == NOW - timedelta(days=2)

    unlink_identity(identity=identity, expected_version=2, actor=staff)
    assert shown(staff_client, old_contact) == LONG_AGO


def task(contact, staff, create=create_follow_up, **fields):
    return create(
        contact_id=contact.id,
        title="Seguimento fictício",
        due_at=NOW,
        owner=staff,
        waiting_on="CLINIC",
        **fields,
    )


@pytest.mark.parametrize(
    "work",
    [
        lambda contact, staff: add_note(contact_id=contact.id, body="Ligou hoje.", author=staff),
        lambda contact, staff: task(contact, staff, actor=staff),
        lambda contact, staff: task(contact, staff, create=create_system_follow_up),
        lambda contact, staff: move_card(
            card=contact.journey_card, to_stage="PENDENCIA", expected_version=1, actor=staff
        ),
        lambda contact, staff: record_consent(
            contact=contact,
            purpose="MARKETING",
            decision="WITHDRAWN",
            policy_version="1.0",
            source="STAFF",
            actor=staff,
        ),
    ],
    ids=["note", "task", "automatic task", "move", "consent"],
)
def test_notes_tasks_moves_and_consents_count(staff_client, staff, old_contact, work):
    work(old_contact, staff)

    assert shown(staff_client, old_contact) == NOW


def test_closing_a_task_counts(staff_client, staff, old_contact):
    row = task(old_contact, staff, actor=staff)
    FollowUp.objects.filter(id=row.id).update(created_at=LONG_AGO)
    assert shown(staff_client, old_contact) == LONG_AGO

    complete_follow_up(follow_up=row, expected_version=1, actor=staff)

    assert shown(staff_client, old_contact) == NOW


@pytest.mark.parametrize(
    "work",
    [
        lambda contact, staff: assign_owner(
            card=contact.journey_card, owner=staff, expected_version=1, actor=staff
        ),
        lambda contact, staff: set_service_of_interest(
            card=contact.journey_card,
            service=ClinicService.objects.create(code="pele", label="Pele"),
            expected_version=1,
            actor=staff,
        ),
    ],
    ids=["owner", "interest"],
)
def test_filing_a_contact_is_not_activity(staff_client, staff, old_contact, work):
    work(old_contact, staff)

    assert shown(staff_client, old_contact) == LONG_AGO


def test_what_was_recorded_before_dates_the_contact_too(staff_client, staff, old_contact):
    """The date comes from the history itself, so older rows need no backfill."""
    JourneyCard.objects.filter(contact=old_contact).update(stage="DESISTIU", version=2)
    StageHistory.objects.create(
        card=old_contact.journey_card,
        card_version=2,
        to_stage="DESISTIU",
        source="MANUAL",
        actor=staff,
        occurred_at=NOW - timedelta(days=1),
    )

    assert shown(staff_client, old_contact) == NOW - timedelta(days=1)
    assert not withdrawn_contacts_due_for_anonymization(now=NOW).exists()


def test_someone_who_still_talks_to_the_clinic_is_never_due_for_erasure(staff, old_contact):
    JourneyCard.objects.filter(contact=old_contact).update(stage="DESISTIU")
    assert list(withdrawn_contacts_due_for_anonymization(now=NOW)) == [old_contact]

    conversation(old_contact, NOW - timedelta(days=7))

    assert not withdrawn_contacts_due_for_anonymization(now=NOW).exists()


def test_someone_whose_appointment_changed_this_year_is_not_due_for_erasure(staff, old_contact):
    JourneyCard.objects.filter(contact=old_contact).update(stage="DESISTIU")

    appointment_change(old_contact, staff, NOW - timedelta(days=30))

    assert not withdrawn_contacts_due_for_anonymization(now=NOW).exists()


def test_an_appointment_that_expires_is_not_activity(staff_client, staff, old_contact):
    """Nobody did anything: the job only noticed that the time had passed."""
    JourneyCard.objects.filter(contact=old_contact).update(stage="DESISTIU")
    calendar = Calendar.objects.create(google_calendar_id="a@example.invalid", label="Clínica")
    appointment = Appointment.objects.create(
        calendar=calendar,
        contact=old_contact,
        created_by=staff,
        starts_at=LONG_AGO,
        ends_at=LONG_AGO + timedelta(minutes=45),
        sync_state="SYNCED",
        google_event_id="evento-1",
        client_request_key=uuid.uuid4(),
    )

    assert expire_past_appointments(now=NOW) == 1

    assert appointment.history.get().occurred_at == NOW
    assert shown(staff_client, old_contact) == LONG_AGO
    assert list(withdrawn_contacts_due_for_anonymization(now=NOW)) == [old_contact]


@pytest.fixture
def google(monkeypatch):
    provider = FakeCalendar()
    monkeypatch.setattr(providers, "calendar", lambda: provider)
    return provider


def book(contact, staff, starts_at):
    """Booked long ago, as the last thing that happened with the contact."""
    calendar = Calendar.objects.create(google_calendar_id="a@example.invalid", label="Clínica")
    with time_machine.travel(LONG_AGO, tick=False):
        return book_appointment(
            contact_id=contact.id,
            calendar_id=calendar.id,
            starts_at=starts_at,
            ends_at=starts_at + timedelta(minutes=45),
            client_request_key=uuid.uuid4(),
            actor=staff,
        )


@pytest.mark.parametrize("what", ["moved", "cancelled", "cancelled once over", "attended"])
def test_what_staff_do_with_an_appointment_counts(staff_client, staff, old_contact, google, what):
    ahead = what in ("moved", "cancelled")
    starts_at = NOW + timedelta(days=10) if ahead else NOW - timedelta(hours=2)
    appointment = book(old_contact, staff, starts_at)
    # Not the first consultation, so that its attendance doesn't move the card as well.
    Appointment.objects.filter(id=appointment.id).update(is_first_consultation=False)
    change = {"appointment": appointment, "expected_version": 1, "actor": staff}

    if what == "moved":
        reschedule_appointment(
            starts_at=starts_at + timedelta(days=1),
            ends_at=starts_at + timedelta(days=1, minutes=45),
            **change,
        )
    elif what.startswith("cancelled"):
        cancel_appointment(**change)
    else:
        record_attendance(attended=True, **change)

    assert shown(staff_client, old_contact) == NOW


def change_in_google(google, appointment, when, **changes):
    """Someone changes the event in Google, and the next sync brings it here."""
    calendar_id = appointment.calendar.google_calendar_id
    event = google.get_event(calendar_id=calendar_id, event_id=appointment.google_event_id)
    google.restore_event(
        calendar_id=calendar_id,
        request_key=appointment.client_request_key,
        event=replace(event, etag=f"changed-{google.revision}", **changes),
    )
    with time_machine.travel(when, tick=False):
        assert sync_calendar(calendar_id=appointment.calendar_id) == 1


@pytest.mark.parametrize(
    "change",
    [
        {
            "starts_at": NOW + timedelta(days=11),
            "ends_at": NOW + timedelta(days=11, minutes=45),
        },
        {"cancelled": True},
    ],
    ids=["moved", "cancelled"],
)
def test_a_change_made_in_google_counts_once(staff_client, staff, old_contact, google, change):
    appointment = book(old_contact, staff, NOW + timedelta(days=10))
    yesterday = NOW - timedelta(days=1)

    change_in_google(google, appointment, yesterday, **change)
    assert shown(staff_client, old_contact) == yesterday

    if "cancelled" in change:  # Google can change a deleted event again
        change_in_google(google, appointment, NOW)
        assert shown(staff_client, old_contact) == yesterday


@pytest.mark.parametrize(
    ("starts_at", "seen"),
    [(NOW + timedelta(days=10), NOW), (LONG_AGO + timedelta(days=1), LONG_AGO)],
    ids=["ahead", "over"],
)
def test_an_import_counts_while_the_appointment_is_ahead(
    staff_client, staff, old_contact, google, starts_at, seen
):
    """Bringing in last year's events is filing, not something that happened with the contact."""
    calendar = Calendar.objects.create(google_calendar_id="a@example.invalid", label="Clínica")
    event = google.create_event(
        calendar_id=calendar.google_calendar_id,
        request_key=uuid.uuid4(),
        draft=EventDraft("Consulta fictícia", starts_at, starts_at + timedelta(minutes=45)),
    )

    import_google_event(
        calendar_id=calendar.id,
        google_event_id=event.event_id,
        reviewed_etag=event.etag,
        contact_id=old_contact.id,
        actor=staff,
    )

    assert shown(staff_client, old_contact) == seen


@pytest.mark.parametrize("what", ["cancelled here", "over", "over, then deleted", "exported"])
def test_what_only_a_sync_wrote_is_not_activity(staff_client, staff, old_contact, google, what):
    """Google's side of an appointment that is over or cancelled; nobody talked to the contact."""
    if what == "exported":  # again; the first time Google has a booking, it can move the card
        appointment_change(old_contact, staff, LONG_AGO)
        Appointment.objects.update(google_event_id="fictional-event-that-is-gone")
        appointment = Appointment.objects.get()
        export_backend_appointment(
            appointment_id=appointment.id,
            expected_version=1,
            target_calendar_id=appointment.calendar_id,
            actor=staff,
        )
    elif what == "cancelled here":
        appointment = book(old_contact, staff, NOW + timedelta(days=10))
        with time_machine.travel(LONG_AGO, tick=False):
            cancel_appointment(appointment=appointment, expected_version=1, actor=staff)
        change_in_google(google, appointment, NOW)
    else:
        appointment = book(old_contact, staff, LONG_AGO + timedelta(days=1))
        change_in_google(google, appointment, NOW, title="Outro", cancelled=what != "over")

    assert appointment.history.filter(occurred_at=NOW).exists()
    assert shown(staff_client, old_contact) == LONG_AGO
    JourneyCard.objects.filter(contact=old_contact).update(stage="DESISTIU")
    assert list(withdrawn_contacts_due_for_anonymization(now=NOW)) == [old_contact]


def test_a_new_contact_answers_with_its_activity(staff_client):
    created = staff_client.post(
        "/api/v1/contacts", {"display_name": "Rui Fictício"}, content_type="application/json"
    )

    assert created.status_code == 201
    assert datetime.fromisoformat(created.json()["last_activity_at"]) == NOW


def test_a_longer_list_costs_the_same_queries(staff_client, django_assert_max_num_queries):
    for index in range(12):
        row = Contact.objects.create(display_name=f"Contacto {index}", source="MANUAL")
        JourneyCard.objects.create(contact=row)

    with django_assert_max_num_queries(4):  # session, user, count, page
        assert len(staff_client.get("/api/v1/contacts").json()["results"]) == 12
