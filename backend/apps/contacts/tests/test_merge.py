"""Merging two contacts of one person (RF-04): everything recorded about either ends up with the
one that stays, on every page. Fictional records only."""

import itertools
import json
import uuid
from contextlib import contextmanager
from datetime import timedelta
from functools import partial
from unittest.mock import patch

import pytest
import time_machine
from django.contrib.auth import get_user_model
from django.db import connection, transaction
from django.db.models import Q
from django.utils import timezone

from apps.accounts.models import GoogleCalendarConnection, GoogleCalendarSelection
from apps.accounts.services import save_google_connection
from apps.campaigns.models import Campaign
from apps.campaigns.services import submit_lead
from apps.contacts.models import Contact, DuplicateCandidate
from apps.contacts.selectors import (
    find_by_phone,
    get_duplicate,
    has_opted_out,
    has_reminder_opt_out,
    withdrawn_contacts_due_for_anonymization,
)
from apps.contacts.services import (
    create_contact,
    record_consent,
    resolve_duplicate,
    update_contact,
)
from apps.contacts.tests.private import citizen_card_unread
from apps.core.errors import ConflictError, DomainError
from apps.core.models import AuditEvent
from apps.core.tests.races import (
    after_commit_of_next_save,
    after_statement,
    at_once,
    finish,
    in_thread,
    is_blocked,
)
from apps.integrations import providers
from apps.integrations.calendar import EventDraft, FakeCalendar
from apps.integrations.errors import ProviderUnavailable
from apps.journey.models import ClinicService, FollowUp, JourneyCard, JourneyStage
from apps.journey.services import add_note, create_follow_up, move_card
from apps.messaging import services as messaging
from apps.messaging import tasks
from apps.messaging.models import ChannelAccount, ChannelIdentity, Conversation
from apps.messaging.services import link_identity
from apps.messaging.tests.test_notification_preparation import (
    dispatch_source as dispatch_source,
)
from apps.messaging.tests.test_notification_preparation import (
    prepared_source as prepared_source,
)
from apps.scheduling.models import Appointment, Calendar, NotificationJob
from apps.scheduling.services import (
    book_appointment,
    dispatch_due_notifications,
    import_google_event,
    import_personal_google_event,
    record_attendance,
)

pytestmark = pytest.mark.django_db

PHONE = "+351910000010"


@pytest.fixture
def left():
    """Ana Teste left her details on the landing page two days ago, from a campaign."""
    Campaign.objects.create(source_system="LANDING_PAGE", utm_campaign="verao", label="Verão")
    with time_machine.travel(timezone.now() - timedelta(days=2), tick=False):
        return submit_lead(
            source="LANDING_PAGE",
            idempotency_key="form-1",
            name="Ana Teste",
            phone=PHONE,
            email=None,
            privacy_accepted=True,
            marketing_opt_in=False,
            policy_version="1.0",
            utm={"utm_campaign": "verao"},
        ).submission.contact


@pytest.fixture
def kept(left, staff):
    """Today reception created her again, with the same phone."""
    return create_contact(
        display_name="Ana Teste Fictícia", source="MANUAL", phone=PHONE, actor=staff
    )


@pytest.fixture
def calendar(monkeypatch):
    provider = FakeCalendar()
    monkeypatch.setattr(providers, "calendar", lambda: provider)
    return Calendar.objects.create(google_calendar_id="c@example.invalid", label="Clínica")


@pytest.fixture
def own_calendar(staff, monkeypatch):
    """What reception books goes to their own Google calendar when they connected one."""
    provider = FakeCalendar()
    monkeypatch.setattr(providers, "calendar_for_connection", lambda _: provider)
    monkeypatch.setattr(
        provider,
        "list_calendars",
        lambda: [{"id": "rececao@example.invalid", "primary": True, "accessRole": "owner"}],
        raising=False,
    )
    return GoogleCalendarSelection.objects.create(
        connection=connect_google(staff),
        google_calendar_id="rececao@example.invalid",
        label="Receção",
    )


def connect_google(user):
    return save_google_connection(
        actor=user,
        google_subject=f"subject-{user.username}",
        account_email=f"{user.username}@example.invalid",
        refresh_token="fictional-token",
        scopes="calendar.events",
    )


def came_in(name="Ana Teste", *, days_ago, **details):
    with time_machine.travel(timezone.now() - timedelta(days=days_ago), tick=False):
        return create_contact(display_name=name, source="MANUAL", **details)


def candidate(one, other):
    both = Q(contact_a__in=[one, other], contact_b__in=[one, other])
    return DuplicateCandidate.objects.get(both)


def merge(kept, left, actor):
    """From a page that shows both as they are now."""
    pair = get_duplicate(duplicate_id=candidate(kept, left).id)
    return resolve_duplicate(
        candidate=pair, decision="MERGED", keep=kept.id, expected_version=pair.version, actor=actor
    )


def refuse(contact, staff, purpose="MESSAGING"):
    return record_consent(
        contact=contact,
        purpose=purpose,
        decision="WITHDRAWN",
        policy_version="1.0",
        source="STAFF",
        actor=staff,
    )


def talk(contact, provider):
    account = ChannelAccount.objects.create(
        provider=provider, external_account_id=f"merge-{provider}", label=provider
    )
    identity = ChannelIdentity.objects.create(
        channel_account=account,
        external_identity_id="351910000010",
        contact=contact,
        link_state="LINKED" if contact else "UNLINKED",
    )
    return Conversation.objects.create(channel_identity=identity, last_message_at=timezone.now())


def book(contact, calendar, staff, *, days):
    """In a calendar of the clinic or, without one, in their own."""
    starts_at = timezone.now() + timedelta(days=days)
    return book_appointment(
        contact_id=contact.id,
        calendar_id=calendar and calendar.id,
        starts_at=starts_at,
        ends_at=starts_at + timedelta(minutes=45),
        client_request_key=uuid.uuid4(),
        actor=staff,
    )


def google_is_down():
    return patch.object(providers.calendar(), "create_event", side_effect=ProviderUnavailable())


def attend(appointment, staff):
    with time_machine.travel(appointment.ends_at, tick=False):
        record_attendance(
            appointment=appointment,
            attended=True,
            expected_version=appointment.version,
            actor=staff,
        )


def give_task(contact, staff):
    return create_follow_up(
        contact_id=contact.id,
        title="Ligar para confirmar interesse",
        due_at=timezone.now(),
        owner=staff,
        waiting_on="CLINIC",
        actor=staff,
    )


def test_every_page_shows_one_person_with_everything_of_both(
    staff_client, staff, kept, left, calendar
):
    chats = [talk(kept, "INSTAGRAM"), talk(left, "WHATSAPP")]
    appointment, task = book(left, calendar, staff, days=3), give_task(left, staff)
    add_note(contact_id=kept.id, body="Ligou de manhã.", author=staff)
    add_note(contact_id=left.id, body="Prefere a tarde.", author=staff)
    (pair,) = staff_client.get("/api/v1/duplicates").json()["results"]

    response = staff_client.post(
        f"/api/v1/duplicates/{pair['id']}/resolve",
        {"decision": "MERGED", "keep": str(kept.id), "version": pair["version"]},
        content_type="application/json",
    )

    assert (response.status_code, response.json()["state"]) == (200, "MERGED")

    def page(path, **query):
        body = staff_client.get(f"/api/v1/{path}", query).json()
        return body["results"] if isinstance(body, dict) and "count" in body else body

    record = page(f"contacts/{kept.id}/record")
    assert {row["id"] for row in record["conversations"]} == {str(chat.id) for chat in chats}
    assert [row["id"] for row in record["appointments"]] == [str(appointment.id)]
    assert record["card"]["stage"] == "PRIMEIRA_CONSULTA_MARCADA"
    assert [row["id"] for row in page("follow-ups", contact=kept.id)] == [str(task.id)]
    notes = page(f"contacts/{kept.id}/notes")
    assert {note["body"] for note in notes} == {"Ligou de manhã.", "Prefere a tarde."}
    assert kept.lead_submissions.count() == 1

    # The contact list, the board, the booking form, the inbox and the duplicates agree.
    assert [row["id"] for row in page("contacts")] == [str(kept.id)]
    assert [row["contact"] for row in page("journey/board")] == [str(kept.id)]
    assert [row["id"] for row in page("agenda/options")["contacts"]] == [str(kept.id)]
    assert {row["display_name"] for row in page("conversations")} == {"Ana Teste Fictícia"}
    assert page("duplicates") == []


NOVO, PENDENCIA, SEGUE, MARCADA, FALTOU, REALIZADA, DESISTIU = JourneyStage.values


def reached(stage, staff, *, days_ago):
    """Someone who got to `stage` that many days ago."""
    contact = came_in(days_ago=days_ago if stage == NOVO else days_ago + 10, phone=PHONE)
    if stage != NOVO:
        with time_machine.travel(timezone.now() - timedelta(days=days_ago), tick=False):
            move_card(
                card=contact.journey_card,
                to_stage=stage,
                expected_version=1,
                actor=staff,
                reason=f"Adiou há {days_ago} dias." if stage == DESISTIU else "",
            )
    return contact


@pytest.mark.parametrize(
    ("kept_at", "left_at", "expected"),  # each stage with how many days ago it started
    [
        ((NOVO, 1), (SEGUE, 5), (SEGUE, 5)),
        ((SEGUE, 1), (MARCADA, 5), (MARCADA, 5)),
        ((MARCADA, 1), (FALTOU, 5), (FALTOU, 5)),
        ((REALIZADA, 5), (NOVO, 1), (REALIZADA, 5)),
        ((SEGUE, 1), (SEGUE, 5), (SEGUE, 5)),  # waiting since the first of the two
        ((SEGUE, 5), (SEGUE, 1), (SEGUE, 5)),
        ((DESISTIU, 5), (NOVO, 1), (NOVO, 1)),  # gave up, then came back
        ((REALIZADA, 5), (DESISTIU, 1), (DESISTIU, 1)),
        ((DESISTIU, 1), (REALIZADA, 5), (DESISTIU, 1)),
        ((DESISTIU, 5), (DESISTIU, 1), (DESISTIU, 1)),  # gave up twice: the last one counts
        ((DESISTIU, 1), (DESISTIU, 5), (DESISTIU, 1)),
    ],
)
def test_the_card_is_as_far_along_as_either_was(staff, kept_at, left_at, expected):
    kept, left = (reached(stage, staff, days_ago=days) for stage, days in (kept_at, left_at))

    merge(kept, left, staff)

    card = JourneyCard.objects.get(contact=kept)
    stage, days = expected
    assert (card.stage, card.stage_entered_at) == (stage, timezone.now() - timedelta(days=days))
    assert card.withdrawal_reason == (f"Adiou há {days} dias." if stage == DESISTIU else "")
    merges = card.history.filter(source="MERGE").values_list(
        "from_stage", "to_stage", "actor", "occurred_at", "reason"
    )
    assert list(merges) == [(kept_at[0], stage, staff.id, timezone.now(), card.withdrawal_reason)]


@pytest.mark.parametrize("stays", ["the merged one", "the third"])
@pytest.mark.parametrize(
    ("first", "second", "third", "expected"),
    [
        ((DESISTIU, 20), (DESISTIU, 5), (SEGUE, 10), DESISTIU),
        ((REALIZADA, 20), (PENDENCIA, 2), (DESISTIU, 5), REALIZADA),
        ((NOVO, 30), (REALIZADA, 20), (DESISTIU, 5), DESISTIU),
    ],
    ids=["gave up twice", "came back after giving up", "merging is not a step of theirs"],
)
def test_a_second_merge_still_knows_their_last_step(staff, first, second, third, expected, stays):
    one, two, other = (
        reached(stage, staff, days_ago=days) for stage, days in (first, second, third)
    )
    merge(one, two, staff)

    kept, left = (one, other) if stays == "the merged one" else (other, one)
    merge(kept, left, staff)

    assert JourneyCard.objects.get(contact=kept).stage == expected


def test_the_history_shows_the_steps_of_both(staff_client, staff, kept, left):
    with time_machine.travel(timezone.now() + timedelta(hours=1), tick=False):
        card = move_card(
            card=left.journey_card, to_stage="PENDENCIA", expected_version=1, actor=staff
        )
        move_card(card=card, to_stage="ACOMPANHAMENTO", expected_version=2, actor=staff)
    with time_machine.travel(timezone.now() + timedelta(hours=2), tick=False):
        merge(kept, left, staff)
        steps = staff_client.get(f"/api/v1/journey/cards/{kept.journey_card.id}/history").json()

    assert [(step["to_stage"], step["source"], step["actor_name"]) for step in steps] == [
        ("ACOMPANHAMENTO", "MERGE", "Equipa Receção"),
        ("ACOMPANHAMENTO", "MANUAL", "Equipa Receção"),
        ("PENDENCIA", "MANUAL", "Equipa Receção"),
        ("NOVO_CONTACTO", "MANUAL", "Equipa Receção"),
        ("NOVO_CONTACTO", "LEAD_INTAKE", None),
    ]


def test_the_one_that_stays_keeps_its_details_and_gets_what_it_lacks(staff, kept, left):
    laser = ClinicService.objects.create(code="laser", label="Laser")
    first_seen = left.entered_at
    for field, value in (("email", "ana@example.invalid"), ("address", "Rua de Exemplo, 1")):
        setattr(left, field, value)
    left.save()
    JourneyCard.objects.filter(contact=left).update(service_of_interest=laser, owner=staff)

    merge(kept, left, staff)

    kept.refresh_from_db()
    assert (kept.display_name, kept.phone) == ("Ana Teste Fictícia", PHONE)
    assert (kept.email, kept.address) == ("ana@example.invalid", "Rua de Exemplo, 1")
    assert (kept.source, kept.campaign.label, kept.entered_at) == (
        "LANDING_PAGE",
        "Verão",
        first_seen,
    )
    assert (kept.journey_card.service_of_interest, kept.journey_card.owner) == (laser, staff)
    assert find_by_phone(phone=PHONE).get() == kept
    left.refresh_from_db()
    assert (left.merged_into, left.version, kept.version) == (kept, 2, 2)


def test_a_retired_owner_or_service_does_not_come_along(staff, kept, left):
    former = get_user_model().objects.create_user(username="antiga", is_active=False)
    retired = ClinicService.objects.create(code="antigo", label="Antigo", is_active=False)
    JourneyCard.objects.filter(contact=left).update(owner=former, service_of_interest=retired)

    merge(kept, left, staff)

    card = JourneyCard.objects.get(contact=kept)
    assert (card.owner, card.service_of_interest) == (None, None)


def test_what_both_have_stays_as_it_was(staff, kept, left):
    """Kept the other way round: the first to come also stays."""
    laser, skin = (ClinicService.objects.create(code=code, label=code) for code in ("a", "b"))
    for contact, service in ((left, laser), (kept, skin)):
        contact.email = "ana@example.invalid"
        contact.phone = PHONE if contact == left else "+351910000011"
        contact.save()
        JourneyCard.objects.filter(contact=contact).update(service_of_interest=service)

    merge(left, kept, staff)

    left.refresh_from_db()
    assert (left.display_name, left.phone, left.source) == ("Ana Teste", PHONE, "LANDING_PAGE")
    assert left.journey_card.service_of_interest == laser


@pytest.mark.parametrize(("own", "after"), [(None, "00000001"), ("00000002", "00000002")])
def test_the_citizen_card_moves_without_being_read(admin_client, staff, kept, left, own, after):
    Contact.objects.filter(id=left.id).update(citizen_card="00000001")
    Contact.objects.filter(id=kept.id).update(citizen_card=own)

    with citizen_card_unread():
        merge(kept, left, staff)

    audit = AuditEvent.objects.get(entity_id=kept.id, action="MERGE")
    assert ("citizen_card" in audit.changes) == (own is None)
    revealed = admin_client.post(f"/api/v1/contacts/{kept.id}/citizen-card").json()
    assert revealed == {"citizen_card": after}


def test_a_refusal_survives_the_merge(staff_client, staff, kept, left):
    for contact, purpose, decision in (
        (left, "MESSAGING", "WITHDRAWN"),
        (left, "REMINDERS", "DECLINED"),
        (kept, "MARKETING", "GRANTED"),
    ):
        record_consent(
            contact=contact,
            purpose=purpose,
            decision=decision,
            policy_version="1.0",
            source="STAFF",
            actor=staff,
        )

    merge(kept, left, staff)

    assert has_opted_out(contact_id=kept.id, purpose="MESSAGING")
    assert has_reminder_opt_out(contact_id=kept.id)
    assert not has_opted_out(contact_id=kept.id, purpose="MARKETING")  # granted after refusing
    consents = staff_client.get(f"/api/v1/contacts/{kept.id}/consents").json()
    assert len(consents) == 5  # two of them came with the lead


@pytest.mark.parametrize("earliest", ["kept", "left"])
def test_one_person_has_one_first_consultation(staff, kept, left, calendar, earliest):
    days = {"kept": (1, 4), "left": (4, 1)}[earliest]
    rows = [
        book(contact, calendar, staff, days=days)
        for contact, days in zip((kept, left), days, strict=True)
    ]
    assert all(row.is_first_consultation for row in rows)

    merge(kept, left, staff)

    first, later = kept.appointments.order_by("starts_at")
    assert (first.is_first_consultation, later.is_first_consultation) == (True, False)
    attend(first, staff)
    kept.journey_card.refresh_from_db()
    assert kept.journey_card.stage == "REALIZADA"
    lost = AuditEvent.objects.filter(entity_id=later.id, changes__has_key="is_first_consultation")
    assert (lost.get().actor, lost.get().changes) == (
        staff,
        {"is_first_consultation": [True, False]},
    )


@pytest.mark.parametrize(
    ("earliest", "stays"),
    [({"sync_state": "FAILED"}, True), ({"state": "CANCELLED"}, False)],
    ids=["its last change failed", "it was cancelled"],
)
def test_the_first_consultation_is_the_earliest_that_counts(
    staff, kept, left, calendar, earliest, stays
):
    first, later = (
        book(contact, calendar, staff, days=days) for contact, days in ((kept, 1), (left, 4))
    )
    Appointment.objects.filter(id=first.id).update(**earliest)

    merge(kept, left, staff)

    marked = kept.appointments.exclude(state="CANCELLED").get(is_first_consultation=True)
    assert marked == (first if stays else later)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("fails", ["the booking under way", "the other one, before"])
def test_the_booking_google_has_is_the_first_consultation(staff, kept, left, calendar, fails):
    """The merge lands while Google hasn't answered yet about the booking of `left`."""
    merged_meanwhile = after_commit_of_next_save(Appointment, lambda _: merge(kept, left, staff))
    if fails == "the booking under way":
        real = book(kept, calendar, staff, days=4)
        with merged_meanwhile, google_is_down(), pytest.raises(DomainError):
            book(left, calendar, staff, days=1)
    else:
        with google_is_down(), pytest.raises(DomainError):
            book(kept, calendar, staff, days=1)
        with merged_meanwhile:
            real = book(left, calendar, staff, days=4)

    attend(real, staff)

    kept.journey_card.refresh_from_db()
    assert kept.journey_card.stage == "REALIZADA"


@pytest.fixture(params=["clinic", "own calendar"])
def booking(request, left, calendar, staff):
    """A request to book for `left`, which a page can send again."""
    if request.param == "own calendar":
        request.getfixturevalue("own_calendar")
    return {
        "contact_id": left.id,
        "calendar_id": calendar.id if request.param == "clinic" else None,
        "starts_at": timezone.now() + timedelta(days=3),
        "ends_at": timezone.now() + timedelta(days=3, minutes=45),
        "client_request_key": uuid.uuid4(),
        "actor": staff,
    }


@pytest.mark.parametrize("what", ["the answer was lost", "Google failed"])
def test_a_booking_sent_again_after_the_merge_is_the_same_one(staff, kept, left, booking, what):
    google = (
        providers.calendar() if booking["calendar_id"] else providers.calendar_for_connection(0)
    )
    if what == "Google failed":
        down = patch.object(google, "create_event", side_effect=ProviderUnavailable())
        with down, pytest.raises(DomainError):
            book_appointment(**booking)
    else:
        book_appointment(**booking)
    merge(kept, left, staff)

    again = book_appointment(**booking)

    assert (again.contact_id, again.sync_state) == (kept.id, "SYNCED")
    assert Appointment.objects.get() == again
    assert [len(events) for events in google.events.values()] == [1]


@pytest.fixture(params=["clinic", "own calendar"])
def importing(request, staff, left, calendar, own_calendar):
    """The Google calendar with an event, and the import of that event for `left`."""
    if request.param == "clinic":
        target, google, service = calendar, providers.calendar(), import_google_event
    else:
        target, google = own_calendar, providers.calendar_for_connection(0)
        service = import_personal_google_event
    starts_at = timezone.now() + timedelta(days=3)
    event = google.create_event(
        calendar_id=target.google_calendar_id,
        request_key=uuid.uuid4(),
        draft=EventDraft("Consulta fictícia", starts_at, starts_at + timedelta(minutes=45)),
    )
    return google, lambda: service(
        calendar_id=target.id,
        google_event_id=event.event_id,
        reviewed_etag=event.etag,
        contact_id=left.id,
        actor=staff,
    )


def test_an_import_sent_again_after_the_merge_is_the_same_one(staff, kept, left, importing):
    _, send = importing
    imported = send()
    merge(kept, left, staff)

    again = send()

    assert (again, again.contact_id) == (imported, kept.id)


def test_pages_left_open_are_told_that_things_moved(staff_client, staff, kept, left, calendar):
    chat, task = talk(left, "WHATSAPP"), give_task(left, staff)
    appointment = book(left, calendar, staff, days=3)

    merge(kept, left, staff)

    for path, change in (
        (f"channel-identities/{chat.channel_identity_id}/unlink", {}),
        (f"follow-ups/{task.id}/complete", {}),
        (f"journey/cards/{kept.journey_card.id}/move", {"to_stage": "PENDENCIA"}),
    ):
        response = staff_client.post(
            f"/api/v1/{path}", {"version": 1, **change}, content_type="application/json"
        )
        assert response.status_code == 409, path
    # Confirmations and reminders belong to this version of the appointment, so it stays.
    assert Appointment.objects.get().version == appointment.version


def test_a_merged_contact_can_be_merged_again_and_old_links_still_work(staff_client, staff, left):
    second, third = (
        create_contact(display_name=name, source="MANUAL", phone=PHONE) for name in ("B", "C")
    )
    refuse(left, staff)
    add_note(contact_id=left.id, body="Prefere a tarde.", author=staff)
    task = give_task(second, staff)

    merge(second, left, staff)
    merge(third, second, staff)

    def page(path, **query):
        return staff_client.get(f"/api/v1/{path}", query).json()

    for contact in (left, second, third):
        record = page(f"contacts/{contact.id}/record")
        assert record["contact"]["id"] == record["card"]["contact"] == str(third.id)
        assert page(f"contacts/{contact.id}") == record["contact"]
        (note,) = page(f"contacts/{contact.id}/notes")["results"]
        assert note["body"] == "Prefere a tarde."
        (row,) = page("follow-ups", contact=contact.id)["results"]
        assert row["id"] == str(task.id)
        assert len(page(f"contacts/{contact.id}/consents")) == 3  # two came with the lead
        steps = page(f"journey/cards/{contact.journey_card.id}/history")
        sources = sorted(step["source"] for step in steps)
        assert sources == ["LEAD_INTAKE", "MANUAL", "MANUAL", "MERGE", "MERGE"]

    # Reading follows the merge; changing details needs the page to load the right contact.
    for contact in (left, second):
        response = staff_client.patch(
            f"/api/v1/contacts/{contact.id}",
            {"version": 2, "display_name": "Outro nome"},
            content_type="application/json",
        )
        assert response.json()["error"]["code"] == "contact_unavailable"


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("page", ["record", "notes", "consents", "follow-ups", "history"])
def test_a_merge_while_an_old_link_is_read_hides_nothing(
    staff_client, staff, kept, left, calendar, page
):
    """The link is to someone merged earlier. A colleague merges the one that stayed into another at
    any moment of the read: after its first statement, its second and so on."""
    talk(left, "WHATSAPP")
    book(left, calendar, staff, days=3)
    add_note(contact_id=left.id, body="Prefere a tarde.", author=staff)
    give_task(left, staff)
    refuse(left, staff)
    merge(kept, left, staff)
    path = {
        "follow-ups": f"follow-ups?contact={left.id}",
        "history": f"journey/cards/{left.journey_card.id}/history",
    }.get(page, f"contacts/{left.id}/{page}")

    def read():
        shown = staff_client.get(f"/api/v1/{path}").json()
        if page == "record":
            (talked,), (booked,), card = (
                shown[part] for part in ("conversations", "appointments", "card")
            )
            assert card["stage"] == "PRIMEIRA_CONSULTA_MARCADA"
            whose = {shown["contact"]["id"], *(part["contact"] for part in (talked, booked, card))}
            assert len(whose) == 1
        elif page == "history":
            assert "PRIMEIRA_CONSULTA_MARCADA" in [step["to_stage"] for step in shown]
            assert [step["source"] for step in shown].count("LEAD_INTAKE") == 1
            assert [step["source"] for step in shown].count("MERGE") >= 1
        elif page == "consents":
            assert len(shown) == 3  # two came with the lead
        else:
            assert (shown["count"], len(shown["results"])) == (1, 1)

    def merge_elsewhere(kept, left):
        thread, _, outcome = in_thread(lambda: merge(kept, left, staff).state)
        finish(thread)
        return outcome

    stayed = kept
    for moment in itertools.count(1):
        another = create_contact(display_name=f"Ana {moment}", source="MANUAL", phone=PHONE)
        with after_statement(moment, partial(merge_elsewhere, another, stayed)) as merged:
            read()
        if not merged:
            break
        assert merged == [["MERGED"]]
        stayed = another
    assert moment > 3


def test_the_citizen_card_of_an_old_link_is_that_of_the_one_that_stays(admin_client, staff):
    kept, left = (came_in(days_ago=days, phone=PHONE) for days in (2, 1))
    for contact, number in ((kept, "00000001"), (left, "00000002")):
        Contact.objects.filter(id=contact.id).update(citizen_card=number)
    merge(kept, left, staff)

    revealed = admin_client.post(f"/api/v1/contacts/{left.id}/citizen-card").json()

    assert revealed == {"citizen_card": "00000001"}
    assert AuditEvent.objects.get(action="VIEW_SENSITIVE").entity_id == kept.id


@pytest.mark.parametrize("what", ["came in", "moved", "refused"])
def test_last_activity_counts_what_happened_with_the_other_one(staff_client, staff, what):
    """Merging them is not something that happened with them."""
    kept, left = (came_in(days_ago=days, phone=PHONE) for days in (30, 20))
    two_days_ago = timezone.now() - timedelta(days=2)
    if what == "came in":  # an import can know more than the day it ran
        Contact.objects.filter(id=left.id).update(last_activity_at=two_days_ago)
    with time_machine.travel(two_days_ago, tick=False):
        if what == "moved":
            move_card(card=left.journey_card, to_stage="PENDENCIA", expected_version=1, actor=staff)
        elif what == "refused":
            refuse(left, staff, purpose="MARKETING")

    def only_contact():
        (row,) = staff_client.get("/api/v1/contacts").json()["results"]
        return row["id"], row["last_activity_at"]

    merge(kept, left, staff)
    assert only_contact() == (str(kept.id), "2026-09-22T10:00:00+01:00")

    third = came_in(days_ago=40, phone=PHONE)
    merge(third, kept, staff)
    assert only_contact() == (str(third.id), "2026-09-22T10:00:00+01:00")


def test_only_the_contact_that_stays_is_ever_due_for_erasure(staff):
    """The other one looks withdrawn and silent, because what happened since is with this one."""
    kept, left = came_in(days_ago=0, phone=PHONE), reached(DESISTIU, staff, days_ago=400)
    talk(left, "WHATSAPP")  # wrote today

    merge(kept, left, staff)
    assert not withdrawn_contacts_due_for_anonymization(now=timezone.now()).exists()

    in_a_year = timezone.now() + timedelta(days=366)
    move_card(
        card=kept.journey_card,
        to_stage=DESISTIU,
        expected_version=JourneyCard.objects.get(contact=kept).version,
        actor=staff,
        reason="Preferiu adiar.",
    )
    assert list(withdrawn_contacts_due_for_anonymization(now=in_a_year)) == [kept]


def test_repeating_a_merge_changes_nothing_and_the_audit_has_no_values(staff, kept, left):
    left.email = "ana@example.invalid"
    left.save()

    first = merge(kept, left, staff)
    again = merge(kept, left, staff)

    assert (first.state, first.kept, again.decided_at) == ("MERGED", kept, first.decided_at)
    assert kept.journey_card.history.filter(source="MERGE").count() == 1
    of_the_card = AuditEvent.objects.filter(entity_id=kept.journey_card.id)
    assert not of_the_card.filter(changes__has_key="stage").exists()  # both were in the same one
    audit = AuditEvent.objects.get(action="MERGE")
    assert (audit.entity_id, audit.actor) == (kept.id, staff)
    assert audit.changes == {
        "merged_from": [None, str(left.id)],
        "source": ["MANUAL", "LANDING_PAGE"],
        "campaign": [None, str(left.campaign_id)],
        "entered_at": ["2026-09-24T09:00:00+00:00", "2026-09-22T09:00:00+00:00"],
        "email": ["[REDACTED]", "[REDACTED]"],
    }
    assert "example.invalid" not in json.dumps(audit.changes)


def test_repeating_a_merge_after_the_next_one_is_still_the_same_answer(staff, left):
    second, third = (
        create_contact(display_name=name, source="MANUAL", phone=PHONE) for name in ("B", "C")
    )
    pair = get_duplicate(duplicate_id=candidate(second, left).id)
    answer = {
        "candidate": pair,
        "decision": "MERGED",
        "expected_version": pair.version,
        "actor": staff,
    }
    resolve_duplicate(keep=second.id, **answer)
    merge(third, second, staff)

    assert resolve_duplicate(keep=second.id, **answer).kept == second
    with pytest.raises(ConflictError):
        resolve_duplicate(keep=left.id, **answer)
    assert AuditEvent.objects.filter(action="MERGE").count() == 2


def test_a_phone_that_comes_with_the_merge_is_checked_too(staff_client, staff):
    """B gives its phone to A, and C has that phone."""
    first = create_contact(display_name="A", source="MANUAL", email="ana@example.invalid")
    second = create_contact(
        display_name="B", source="MANUAL", email="ana@example.invalid", phone=PHONE
    )
    third = create_contact(display_name="C", source="MANUAL", phone=PHONE)

    merge(first, second, staff)

    (row,) = staff_client.get("/api/v1/duplicates").json()["results"]
    assert {row["contact_a"]["id"], row["contact_b"]["id"]} == {str(first.id), str(third.id)}


def test_the_contact_that_is_gone_is_not_flagged_again(staff_client, staff, kept, left):
    merge(kept, left, staff)

    new = create_contact(display_name="Ana outra vez", source="MANUAL", phone=PHONE)

    pairs = DuplicateCandidate.objects.filter(Q(contact_a=new) | Q(contact_b=new))
    assert pairs.get() == candidate(kept, new)


# While something else is under way


@pytest.mark.django_db(transaction=True)
def test_a_booking_under_way_ends_with_the_contact_that_stays(staff, kept, left, calendar):
    """A booking reserves, then writes to the calendar; the merge lands in between."""
    with after_commit_of_next_save(Appointment, lambda _: merge(kept, left, staff)):
        booked = book(left, calendar, staff, days=3)

    assert (booked.contact_id, booked.sync_state) == (kept.id, "SYNCED")
    stages = {card.contact_id: card.stage for card in JourneyCard.objects.all()}
    assert stages == {kept.id: "PRIMEIRA_CONSULTA_MARCADA", left.id: "NOVO_CONTACTO"}


@contextmanager
def merge_starts_while_asking(google, question, *merged):
    """The first time that Google is asked this, start the merge; in the end it has worked. A merge
    and whatever adds an appointment both need the tables of calendars and of Google accounts, and
    would block each other if they took them in a different order."""
    answer, merges = getattr(google, question), []

    def ask(**details):
        if not merges:
            merges.append(in_thread(lambda: merge(*merged)))
            assert is_blocked(merges[0][1])
        return answer(**details)

    with patch.object(google, question, ask):
        yield
    ((thread, _, outcome),) = merges
    finish(thread)
    assert outcome[0].state == "MERGED"


@pytest.mark.django_db(transaction=True)
def test_an_import_under_way_ends_with_the_contact_that_stays(staff, kept, left, importing):
    google, send = importing

    with merge_starts_while_asking(google, "get_event", kept, left, staff):
        imported = send()

    assert Appointment.objects.get(id=imported.id).contact_id == kept.id


@pytest.mark.django_db(transaction=True)
def test_a_booking_that_reserves_its_time_ends_with_the_contact_that_stays(
    staff, kept, left, booking
):
    clinic = booking["calendar_id"]
    google = providers.calendar() if clinic else providers.calendar_for_connection(0)

    with merge_starts_while_asking(google, "list_events", kept, left, staff):
        booked = book_appointment(**booking)

    booked = Appointment.objects.get(id=booked.id)
    assert (booked.contact_id, booked.sync_state) == (kept.id, "SYNCED")


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("sent", ["for the first time", "again"])
def test_a_booking_that_waits_for_the_merge_is_for_the_one_that_stays(
    staff, kept, left, booking, sent
):
    if sent == "again":
        book_appointment(**booking)

    with transaction.atomic():
        merge(kept, left, staff)
        thread, pid, outcome = in_thread(lambda: book_appointment(**booking))
        assert is_blocked(pid)

    finish(thread)
    assert outcome == [Appointment.objects.get()]
    assert (outcome[0].contact_id, outcome[0].sync_state) == (kept.id, "SYNCED")


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("new", ["a clinic calendar", "a colleague's own"])
def test_a_booking_in_a_calendar_that_is_newer_than_the_merge(
    staff, kept, left, own_calendar, calendar, new
):
    """The merge holds the calendars there are, so nobody adds one before it ends."""
    colleague = get_user_model().objects.create_user(username="colega")

    def add_calendar_and_book():
        added = None
        if new == "a clinic calendar":
            added = Calendar.objects.create(google_calendar_id="n@example.invalid", label="Nova")
        else:
            connect_google(colleague)
        return book(left, added, colleague, days=3)

    with transaction.atomic():
        merge(kept, left, staff)
        thread, pid, outcome = in_thread(add_calendar_and_book)
        assert is_blocked(pid)

    finish(thread)
    assert (outcome[0].contact_id, outcome[0].sync_state) == (kept.id, "SYNCED")


@pytest.mark.django_db(transaction=True)
def test_attendance_from_an_old_page_waits_for_the_contact_that_stays(staff, kept, left, calendar):
    """Another booking of theirs may be about to become the first consultation."""
    shown = book(left, calendar, staff, days=1)
    merge(kept, left, staff)

    with transaction.atomic():
        Contact.objects.select_for_update().get(id=kept.id)
        thread, pid, outcome = in_thread(lambda: attend(shown, staff))
        assert is_blocked(pid)

    finish(thread)
    assert (outcome, JourneyCard.objects.get(contact=kept).stage) == ([None], "REALIZADA")


@pytest.mark.django_db(transaction=True)
def test_retiring_someone_waits_for_the_merge_that_gives_them_the_card(staff, kept, left):
    owner = get_user_model().objects.create_user(username="de-saida")
    JourneyCard.objects.filter(contact=left).update(owner=owner)

    with transaction.atomic():
        merge(kept, left, staff)
        thread, pid, outcome = in_thread(
            lambda: type(owner).objects.filter(id=owner.id).update(is_active=False)
        )
        assert is_blocked(pid)

    finish(thread)
    assert (outcome, JourneyCard.objects.get(contact=kept).owner) == ([1], owner)


@pytest.mark.django_db(transaction=True)
def test_a_conversation_linked_during_the_merge_is_refused(staff, kept, left):
    identity = talk(None, "WHATSAPP").channel_identity

    with transaction.atomic():
        merge(kept, left, staff)
        thread, pid, outcome = in_thread(
            lambda: link_identity(
                identity=identity, contact_id=left.id, expected_version=1, actor=staff
            )
        )
        assert is_blocked(pid)

    finish(thread)
    assert outcome[0].detail["code"] == "contact_unavailable"
    identity.refresh_from_db()
    assert identity.contact is None


@pytest.mark.django_db(transaction=True)
def test_someone_new_with_the_phone_that_is_moving_is_flagged(staff):
    kept, left = (
        create_contact(display_name=name, source="MANUAL", email="ana@example.invalid", phone=phone)
        for name, phone in (("A", None), ("B", PHONE))
    )

    with transaction.atomic():
        merge(kept, left, staff)
        thread, pid, outcome = in_thread(
            lambda: create_contact(display_name="C", source="MANUAL", phone=PHONE)
        )
        assert is_blocked(pid)

    finish(thread)
    assert candidate(kept, outcome[0]).reasons == ["PHONE"]


@pytest.mark.django_db(transaction=True)
def test_a_contact_edited_under_the_merge_is_looked_at_again(staff, kept, left):
    """They still share the email, but not the phone the staff member saw."""
    for contact in (kept, left):
        contact.email = "ana@example.invalid"
        contact.save()

    with transaction.atomic():
        update_contact(
            contact=left, expected_version=1, actor=staff, changes={"phone": "+351910000011"}
        )
        thread, pid, outcome = in_thread(lambda: merge(kept, left, staff))
        assert is_blocked(pid)

    finish(thread)
    assert isinstance(outcome[0], ConflictError)
    left.refresh_from_db()
    assert (left.phone, left.merged_into) == ("+351910000011", None)


@pytest.fixture
def merging(dispatch_source):
    """A confirmation about to be sent to someone who is also in the list a second time."""
    (job, *_), adapter = dispatch_source
    left = job.appointment.contact
    return create_contact(display_name="Ana T.", source="MANUAL", phone=left.phone), left, job


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    "send",
    [
        lambda job: tasks.dispatch_booking_notification.call(str(job.id)),
        lambda job: dispatch_due_notifications(now=timezone.now()),
    ],
    ids=["its own task", "everything that is due"],
)
def test_a_confirmation_that_waited_for_the_merge_is_sent_once(
    staff, dispatch_source, merging, send
):
    kept, left, job = merging

    with transaction.atomic():
        merge(kept, left, staff)
        thread, pid, outcome = in_thread(lambda: send(job))
        assert is_blocked(pid)

    finish(thread)
    assert outcome in ([None], [1])  # the task answers nothing, the batch how many were due
    job.refresh_from_db()
    assert (job.state, len(dispatch_source[1].outbox)) == ("SENT", 1)


@pytest.mark.django_db(transaction=True)
def test_one_merge_after_another_holds_up_no_message(staff, dispatch_source, merging):
    """Each lands after the work found the contact and before it holds them. Another message is
    due behind this one."""
    kept, left, job = merging
    third = create_contact(display_name="A.", source="MANUAL", phone=left.phone)
    merges = [(kept, left), (third, kept)]
    starts_at = timezone.now() + timedelta(days=2)
    behind = NotificationJob.objects.create(
        appointment=Appointment.objects.create(
            calendar=job.appointment.calendar,
            contact=create_contact(display_name="Rui Fictício", source="MANUAL"),
            created_by=staff,
            starts_at=starts_at,
            ends_at=starts_at + timedelta(minutes=45),
            sync_state="SYNCED",
            google_event_id="fictional-event-behind",
            client_request_key=uuid.uuid4(),
        ),
        appointment_version=1,
        kind="CONFIRMATION",
        due_at=job.due_at,
    )
    NotificationJob.objects.filter(id=job.id).update(due_at=job.due_at - timedelta(minutes=1))

    def merge_before_the_lock(execute, sql, *args):
        if 'FROM "contacts_contact"' in sql and "FOR NO KEY UPDATE" in sql and merges:
            pair = merges.pop(0)
            thread, _, outcome = in_thread(lambda: merge(*pair, staff))
            finish(thread)
            assert outcome[0].state == "MERGED"
        return execute(sql, *args)

    with connection.execute_wrapper(merge_before_the_lock):
        assert dispatch_due_notifications(now=timezone.now()) == 2

    assert merges == []
    for row, contact in ((job, third), (behind, behind.appointment.contact)):
        row.refresh_from_db()
        assert row.appointment.contact == contact
    assert (job.state, len(dispatch_source[1].outbox)) == ("SENT", 1)
    assert behind.state != "SCHEDULED"


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    "work", ["reconcile_notification_outcome", "create_notification_follow_up"]
)
def test_the_rest_of_a_confirmation_goes_on_after_the_merge(staff, merging, work):
    kept, left, job = merging
    job.state, job.error_code = "FAILED", "provider_rejected"
    job.save()

    with transaction.atomic():
        merge(kept, left, staff)
        thread, pid, outcome = in_thread(lambda: getattr(tasks, work).call(str(job.id)))
        assert is_blocked(pid)

    finish(thread)
    assert outcome == [None]
    tasks.create_notification_follow_up.call(str(job.id))
    assert FollowUp.objects.get().contact == kept


@pytest.mark.django_db(transaction=True)
def test_work_that_waited_for_a_merge_lets_go_of_the_contact_that_is_gone(staff, merging):
    """The next merge locks both. Holding one while waiting for the other would be a deadlock."""
    kept, left, job = merging
    job.state, job.error_code = "FAILED", "provider_rejected"
    job.save()

    def next_merge():
        with transaction.atomic():
            Contact.objects.select_for_update().get(pk=kept.pk)
            assert is_blocked(recovery[1])
            return Contact.objects.select_for_update(nowait=True).get(pk=left.pk)

    with transaction.atomic():
        merge(kept, left, staff)
        waiting = in_thread(next_merge)
        assert is_blocked(waiting[1])
        recovery = in_thread(lambda: tasks.create_notification_follow_up.call(str(job.id)))
        assert is_blocked(recovery[1])

    for thread, _, _ in (waiting, recovery):
        finish(thread)
    assert (waiting[2], recovery[2]) == ([left], [None])
    assert FollowUp.objects.get().contact == kept


@pytest.mark.django_db(transaction=True)
def test_a_refusal_through_an_old_link_waits_for_a_message_being_sent(
    staff, dispatch_source, merging, monkeypatch
):
    """Sending holds the contact from checking the refusals until the message is claimed. A
    refusal that names the one that is gone has to wait for the one that stayed."""
    kept, left, job = merging
    merge(kept, left, staff)
    claim, refusing = messaging._claim_delivery, []

    def claim_meanwhile(**message):
        refusing.append(in_thread(lambda: refuse(left, staff)))
        assert is_blocked(refusing[0][1])
        return claim(**message)

    monkeypatch.setattr(messaging, "_claim_delivery", claim_meanwhile)
    tasks.dispatch_booking_notification.call(str(job.id))

    ((thread, _, outcome),) = refusing
    finish(thread)
    assert (outcome[0].contact, len(dispatch_source[1].outbox)) == (kept, 1)
    assert has_opted_out(contact_id=kept.id, purpose="MESSAGING")


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("purpose", ["MESSAGING", "MARKETING"])
def test_a_refusal_that_waited_for_the_merge_is_not_lost(staff, kept, left, purpose):
    with transaction.atomic():
        merge(kept, left, staff)
        thread, pid, outcome = in_thread(lambda: refuse(left, staff, purpose))
        assert is_blocked(pid)

    finish(thread)
    assert outcome == [kept.consents.get(purpose=purpose, decision="WITHDRAWN")]


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("owner", ["clinic", "own calendar"])
def test_a_merge_waits_for_the_calendar_before_it_holds_anything(
    staff, kept, left, calendar, own_calendar, owner
):
    """A calendar sync holds the calendar and then changes appointments one by one. A merge that
    held one of them while waiting for another would deadlock with it."""
    if owner == "clinic":
        held = Calendar.objects.filter(id=calendar.id)
    else:
        held = GoogleCalendarConnection.objects.filter(id=own_calendar.connection_id)

    with transaction.atomic():
        held.select_for_update().get()
        thread, pid, outcome = in_thread(lambda: merge(kept, left, staff))
        assert is_blocked(pid)
        assert len(Contact.objects.select_for_update(nowait=True)) == 2

    finish(thread)
    assert outcome[0].state == "MERGED"


@pytest.mark.django_db(transaction=True)
def test_a_merge_waits_for_those_merged_earlier_before_it_changes_anything(staff, left):
    """Whoever holds one of them may need something that moves with the merge."""
    second, third = (
        create_contact(display_name=name, source="MANUAL", phone=PHONE) for name in ("B", "C")
    )
    merge(second, left, staff)
    task = give_task(second, staff)

    with transaction.atomic():
        Contact.objects.select_for_update().get(id=left.id)
        thread, pid, outcome = in_thread(lambda: merge(third, second, staff))
        assert is_blocked(pid)
        assert FollowUp.objects.select_for_update(nowait=True).get(id=task.id)

    finish(thread)
    assert outcome[0].state == "MERGED"


@pytest.mark.django_db(transaction=True)
def test_two_merges_that_share_a_contact_at_once(staff):
    first, second, third = (
        create_contact(display_name=name, source="MANUAL", phone=PHONE) for name in "ABC"
    )

    outcomes = at_once(
        lambda: merge(first, second, staff),  # B into A
        lambda: merge(third, second, staff),  # B into C
    )

    assert sorted(type(outcome) is ConflictError for outcome in outcomes) == [False, True]
    second.refresh_from_db()
    assert second.merged_into in (first, third)
    assert Contact.objects.filter(merged_into__isnull=False).count() == 1
