"""Moving, assigning and describing a journey card (RF-05–RF-07, R-STATE-STAGE)."""

import threading
import uuid
from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.contacts.models import ANONYMIZED_NAME, Contact
from apps.contacts.services import create_contact
from apps.core.errors import ConflictError, DomainError
from apps.core.models import AuditEvent
from apps.core.tests.races import after_commit_of_next_save, finish, in_thread, is_blocked
from apps.integrations import providers
from apps.integrations.calendar import FakeCalendar
from apps.journey.models import ClinicService, JourneyCard, StageHistory
from apps.journey.services import assign_owner, move_card, set_service_of_interest
from apps.scheduling.models import Appointment, Calendar
from apps.scheduling.services import book_appointment

pytestmark = pytest.mark.django_db


@pytest.fixture
def card(contact):
    """A card that has been waiting in Novo contacto for two days."""
    JourneyCard.objects.filter(contact=contact).update(
        stage_entered_at=timezone.now() - timedelta(days=2)
    )
    return JourneyCard.objects.get(contact=contact)


def request(client, method, path, body):
    return getattr(client, method)(path, body, content_type="application/json")


def move(client, card, to_stage, version=1, **body):
    return request(
        client,
        "post",
        f"/api/v1/journey/cards/{card.id}/move",
        {"to_stage": to_stage, "version": version, **body},
    )


def change(client, card, version=1, **body):
    return request(
        client, "patch", f"/api/v1/journey/cards/{card.id}", {"version": version, **body}
    )


def snapshot(card):
    row = JourneyCard.objects.values().get(id=card.id)
    return row, StageHistory.objects.count(), AuditEvent.objects.count()


def make_unavailable(contact, how):
    other = Contact.objects.create(display_name="Outra Fictícia", source="MANUAL")
    changes = {
        "archived": {"archived_at": timezone.now()},
        "merged": {"merged_into": other},
        "anonymized": {
            "anonymized_at": timezone.now(),
            "display_name": ANONYMIZED_NAME,
            "phone": None,
            "phone_index": None,
            "citizen_card": None,
        },
    }[how]
    Contact.objects.filter(id=contact.id).update(**changes)


def test_moving_a_card_records_the_step(staff_client, staff, card):
    interest = ClinicService.objects.create(code="laser", label="Laser")
    JourneyCard.objects.filter(id=card.id).update(owner=staff, service_of_interest=interest)

    response = move(staff_client, card, "PENDENCIA", reason="  Pediu para ligar amanhã.  ")

    assert response.status_code == 200
    body = response.json()
    assert (body["stage"], body["version"], body["withdrawal_reason"]) == ("PENDENCIA", 2, "")
    assert (body["owner"], body["service_of_interest"]["label"]) == (str(staff.id), "Laser")
    assert body["stage_entered_at"] == "2026-09-24T10:00:00+01:00"
    step = StageHistory.objects.get(card=card)
    assert (step.from_stage, step.to_stage, step.source) == ("NOVO_CONTACTO", "PENDENCIA", "MANUAL")
    assert (step.card_version, step.actor_id, step.appointment_id) == (2, staff.id, None)
    assert step.reason == "Pediu para ligar amanhã."
    audit = AuditEvent.objects.get(entity_type="journey.journeycard", entity_id=card.id)
    assert (audit.actor_id, audit.changes) == (
        staff.id,
        {"stage": ["NOVO_CONTACTO", "PENDENCIA"]},
    )


@pytest.mark.parametrize(
    "send",
    [
        lambda client, card, staff: move(client, card, "PENDENCIA"),
        lambda client, card, staff: change(client, card, owner=str(staff.id)),
        lambda client, card, staff: change(client, card, service_of_interest=None),
    ],
    ids=["move", "owner", "service"],
)
def test_a_card_someone_else_changed_is_not_overwritten(staff_client, staff, card, send):
    JourneyCard.objects.filter(id=card.id).update(version=2, stage="ACOMPANHAMENTO")
    before = snapshot(card)

    response = send(staff_client, card, staff)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"
    assert snapshot(card) == before


def test_withdrawing_keeps_the_reason_and_coming_back_clears_it(staff_client, card):
    withdrawn = move(staff_client, card, "DESISTIU", reason=" Preferiu adiar. ").json()
    assert withdrawn["withdrawal_reason"] == "Preferiu adiar."

    returned = move(staff_client, card, "ACOMPANHAMENTO", version=2).json()

    assert returned["withdrawal_reason"] == ""
    reasons = StageHistory.objects.order_by("card_version").values_list("to_stage", "reason")
    assert list(reasons) == [("DESISTIU", "Preferiu adiar."), ("ACOMPANHAMENTO", "")]
    audits = AuditEvent.objects.filter(entity_id=card.id)
    assert "Preferiu adiar." not in str([event.changes for event in audits])


@pytest.mark.parametrize("reason", ["", "   "])
def test_withdrawing_without_a_reason_changes_nothing(staff, card, reason):
    before = snapshot(card)

    with pytest.raises(ValidationError) as error:
        move_card(card=card, to_stage="DESISTIU", expected_version=1, actor=staff, reason=reason)

    assert "reason" in error.value.detail
    assert snapshot(card) == before


def test_an_endless_reason_is_refused(staff_client, card):
    response = move(staff_client, card, "DESISTIU", reason="x" * 501)

    assert response.status_code == 400
    assert "reason" in response.json()["error"]["details"]


def test_an_unknown_stage_never_reaches_the_card(staff, card):
    before = snapshot(card)

    with pytest.raises(ValidationError):
        move_card(card=card, to_stage="GANHO", expected_version=1, actor=staff)

    assert snapshot(card) == before


def test_moving_to_the_same_stage_says_so(staff_client, card):
    before = snapshot(card)

    response = move(staff_client, card, "NOVO_CONTACTO")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "same_stage"
    assert snapshot(card) == before


@pytest.mark.parametrize("how", ["archived", "merged", "anonymized"])
def test_cards_that_left_the_board_cannot_be_changed(staff_client, staff, contact, card, how):
    make_unavailable(contact, how)
    before = snapshot(card)

    for response in (
        move(staff_client, card, "PENDENCIA"),
        change(staff_client, card, owner=str(staff.id)),
        change(staff_client, card, service_of_interest=None),
    ):
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "contact_unavailable"

    assert snapshot(card) == before


def test_moving_a_card_leaves_its_appointment_alone(staff_client, staff, contact, card):
    calendar = Calendar.objects.create(google_calendar_id="c@example.invalid", label="Clínica")
    appointment = Appointment.objects.create(
        calendar=calendar,
        contact=contact,
        created_by=staff,
        is_first_consultation=True,
        starts_at=timezone.now() + timedelta(days=1),
        ends_at=timezone.now() + timedelta(days=1, minutes=45),
        client_request_key=uuid.uuid4(),
    )
    before = Appointment.objects.values().get(id=appointment.id)

    assert move(staff_client, card, "REALIZADA").status_code == 200

    assert Appointment.objects.values().get(id=appointment.id) == before


def test_the_owner_can_be_set_repeated_and_cleared(staff_client, staff, card):
    JourneyCard.objects.filter(id=card.id).update(stage="DESISTIU", withdrawal_reason="Adiou.")

    assigned = change(staff_client, card, owner=str(staff.id)).json()
    repeated = change(staff_client, card, version=2, owner=str(staff.id)).json()
    cleared = change(staff_client, card, version=2, owner=None).json()

    assert (assigned["owner"], assigned["owner_name"]) == (str(staff.id), "Equipa Receção")
    assert assigned["version"] == repeated["version"] == 2
    assert (cleared["owner"], cleared["owner_name"], cleared["version"]) == (None, None, 3)
    # Nothing else moves: the board counts the days in a stage from when the card entered it.
    kept = (cleared["stage"], cleared["withdrawal_reason"], cleared["stage_entered_at"])
    assert kept == ("DESISTIU", "Adiou.", "2026-09-22T10:00:00+01:00")
    audits = AuditEvent.objects.filter(entity_id=card.id).order_by("occurred_at", "id")
    assert sorted(str(event.changes) for event in audits) == sorted(
        str(changes)
        for changes in (
            {"owner": [None, str(staff.id)]},
            {"owner": [str(staff.id), None]},
        )
    )
    assert {event.actor_id for event in audits} == {staff.id}
    assert not StageHistory.objects.exists()


def test_people_without_a_display_name_appear_by_username(client, card):
    colleague = get_user_model().objects.create_user(username="colega")
    client.force_login(colleague)

    assigned = change(client, card, owner=str(colleague.id)).json()
    move(client, card, "PENDENCIA", version=2)

    (step,) = client.get(f"/api/v1/journey/cards/{card.id}/history").json()
    assert (assigned["owner_name"], step["actor_name"]) == ("colega", "colega")


def test_the_interest_is_replaced_on_the_same_card(staff_client, staff, contact, card):
    first = ClinicService.objects.create(code="laser", label="Depilação a laser")
    second = ClinicService.objects.create(code="pele", label="Tratamento de pele")

    change(staff_client, card, service_of_interest=str(first.id))
    replaced = change(staff_client, card, version=2, service_of_interest=str(second.id)).json()

    assert replaced["service_of_interest"]["label"] == "Tratamento de pele"
    assert replaced["version"] == 3
    assert JourneyCard.objects.filter(contact=contact).count() == 1
    assert (staff.id, {"service_of_interest": [str(first.id), str(second.id)]}) in [
        (event.actor_id, event.changes) for event in AuditEvent.objects.filter(entity_id=card.id)
    ]

    cleared = change(staff_client, card, version=3, service_of_interest=None).json()
    assert (cleared["service_of_interest"], cleared["version"]) == (None, 4)


def test_people_and_services_no_longer_active_are_refused(staff_client, staff, card):
    former = get_user_model().objects.create_user(username="antiga", is_active=False)
    retired = ClinicService.objects.create(code="antigo", label="Antigo", is_active=False)
    before = snapshot(card)

    assert change(staff_client, card, owner=str(former.id)).status_code == 400
    assert change(staff_client, card, service_of_interest=str(retired.id)).status_code == 400
    # The same rule holds when the row was retired after the request was read.
    with pytest.raises(DomainError) as owner_error:
        assign_owner(card=card, owner=former, expected_version=1, actor=staff)
    with pytest.raises(DomainError) as service_error:
        set_service_of_interest(card=card, service=retired, expected_version=1, actor=staff)

    assert owner_error.value.detail["code"] == "owner_unavailable"
    assert service_error.value.detail["code"] == "service_unavailable"
    assert snapshot(card) == before


@pytest.mark.parametrize("path", ["move", ""])
def test_changing_a_card_requires_sign_in(client, card, path):
    url = f"/api/v1/journey/cards/{card.id}/{path}".rstrip("/")

    response = request(client, "post" if path else "patch", url, {"version": 1})

    assert response.status_code == 401


@pytest.mark.django_db(transaction=True)
def test_two_people_moving_one_card_at_once_make_one_move(contact, staff):
    card = contact.journey_card
    barrier = threading.Barrier(2)

    def attempt(to_stage):
        def work():
            barrier.wait(timeout=5)
            return move_card(card=card, to_stage=to_stage, expected_version=1, actor=staff)

        return work

    runs = [in_thread(attempt(stage)) for stage in ("PENDENCIA", "ACOMPANHAMENTO")]
    for thread, _, _ in runs:
        finish(thread)

    results = [outcome[0] for _, _, outcome in runs]
    (winner,) = [result for result in results if isinstance(result, JourneyCard)]
    (loser,) = [result for result in results if isinstance(result, Exception)]
    assert isinstance(loser, ConflictError)
    card.refresh_from_db()
    assert (card.stage, card.version) == (winner.stage, 2)
    assert StageHistory.objects.filter(card=card).count() == 1


def book_first_consultation(contact, staff):
    calendar = Calendar.objects.create(google_calendar_id="c@example.invalid", label="Clínica")
    return book_appointment(
        contact_id=contact.id,
        calendar_id=calendar.id,
        service_id=None,
        starts_at=timezone.now() + timedelta(days=1),
        ends_at=timezone.now() + timedelta(days=1, minutes=45),
        client_request_key=uuid.uuid4(),
        actor=staff,
    )


@pytest.mark.django_db(transaction=True)
def test_moving_a_card_while_its_contact_is_being_booked(contact, staff, monkeypatch):
    """The booking holds the contact when it reaches the card. A move that held the card while
    waiting for the contact would deadlock with it."""
    card = contact.journey_card
    moves = []

    class CalendarWithARace(FakeCalendar):
        def create_event(self, **event):
            moves.append(
                in_thread(
                    lambda: move_card(
                        card=card, to_stage="PENDENCIA", expected_version=1, actor=staff
                    )
                )
            )
            assert is_blocked(moves[0][1])
            return super().create_event(**event)

    provider = CalendarWithARace()
    monkeypatch.setattr(providers, "calendar", lambda: provider)

    book_first_consultation(contact, staff)

    ((thread, _, outcome),) = moves
    finish(thread)
    assert isinstance(outcome[0], ConflictError)  # the booking changed the card first
    card.refresh_from_db()
    assert (card.stage, card.version) == ("PRIMEIRA_CONSULTA_MARCADA", 2)
    assert [step.to_stage for step in card.history.all()] == ["PRIMEIRA_CONSULTA_MARCADA"]


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("field", ["owner", "service"])
def test_whoever_is_retired_while_an_assignment_waits_is_not_assigned(contact, staff, field):
    card = contact.journey_card
    if field == "owner":
        chosen = get_user_model().objects.create_user(username="de-saida")
        change = assign_owner
    else:
        chosen = ClinicService.objects.create(code="laser", label="Laser")
        change = set_service_of_interest

    with transaction.atomic():
        Contact.objects.select_for_update().get(id=contact.id)
        thread, pid, outcome = in_thread(
            lambda: change(card=card, expected_version=1, actor=staff, **{field: chosen})
        )
        assert is_blocked(pid)
        type(chosen).objects.filter(id=chosen.id).update(is_active=False)

    finish(thread)
    assert outcome[0].detail["code"] == f"{field}_unavailable"
    card.refresh_from_db()
    assert (card.owner, card.service_of_interest, card.version) == (None, None, 1)


@pytest.mark.django_db(transaction=True)
def test_a_card_whose_contact_is_archived_while_the_move_waits_stays(contact, staff):
    card = contact.journey_card

    with transaction.atomic():
        Contact.objects.select_for_update().get(id=contact.id)
        thread, pid, outcome = in_thread(
            lambda: move_card(card=card, to_stage="PENDENCIA", expected_version=1, actor=staff)
        )
        assert is_blocked(pid)
        Contact.objects.filter(id=contact.id).update(archived_at=timezone.now())

    finish(thread)
    assert outcome[0].detail["code"] == "contact_unavailable"
    card.refresh_from_db()
    assert (card.stage, card.version) == ("NOVO_CONTACTO", 1)


@pytest.mark.django_db(transaction=True)
def test_a_move_between_the_two_steps_of_a_booking_stays_in_the_history(
    contact, staff, monkeypatch
):
    """A booking reserves, then writes to the calendar. Its card still ends in the booked stage,
    and the colleague's move is a step of its own, not lost."""
    card, provider = contact.journey_card, FakeCalendar()
    monkeypatch.setattr(providers, "calendar", lambda: provider)
    with after_commit_of_next_save(
        Appointment,
        lambda _: move_card(card=card, to_stage="PENDENCIA", expected_version=1, actor=staff),
    ):
        book_first_consultation(contact, staff)

    card.refresh_from_db()
    assert (card.stage, card.version) == ("PRIMEIRA_CONSULTA_MARCADA", 3)
    steps = card.history.order_by("card_version").values_list("from_stage", "to_stage")
    assert list(steps) == [
        ("NOVO_CONTACTO", "PENDENCIA"),
        ("PENDENCIA", "PRIMEIRA_CONSULTA_MARCADA"),
    ]


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("field", ["owner", "service"])
def test_retiring_someone_waits_for_the_assignment_that_chose_them(contact, staff, field):
    card = contact.journey_card
    if field == "owner":
        chosen = get_user_model().objects.create_user(username="de-saida")
        change = assign_owner
    else:
        chosen = ClinicService.objects.create(code="laser", label="Laser")
        change = set_service_of_interest

    with transaction.atomic():
        change(card=card, expected_version=1, actor=staff, **{field: chosen})
        thread, pid, outcome = in_thread(
            lambda: type(chosen).objects.filter(id=chosen.id).update(is_active=False)
        )
        assert is_blocked(pid)

    finish(thread)
    assert outcome == [1]
    card.refresh_from_db()
    assert chosen in (card.owner, card.service_of_interest)


@pytest.mark.django_db(transaction=True)
def test_two_people_can_give_each_other_a_card_at_once(contact, staff):
    """Each holds the other as the new owner, and is held as the author of their own change."""
    colleague = get_user_model().objects.create_user(username="colega")
    other = create_contact(display_name="Outra Fictícia", source="MANUAL")

    with transaction.atomic():
        assign_owner(card=contact.journey_card, owner=colleague, expected_version=1, actor=staff)
        thread, _, outcome = in_thread(
            lambda: assign_owner(
                card=other.journey_card, owner=staff, expected_version=1, actor=colleague
            )
        )
        finish(thread)

    assert outcome[0].owner == staff


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("action", ["move", "assign"])
def test_the_answer_shows_what_this_request_wrote(staff_client, staff, contact, action):
    """Not what a colleague wrote right after it."""
    card = contact.journey_card
    colleague = get_user_model().objects.create_user(username="colega")
    with after_commit_of_next_save(
        JourneyCard,
        lambda saved: assign_owner(
            card=saved, owner=colleague, expected_version=2, actor=colleague
        ),
    ):
        if action == "move":
            shown = move(staff_client, card, "PENDENCIA").json()
        else:
            shown = change(staff_client, card, owner=str(staff.id)).json()

    assert (shown["version"], shown["owner"]) == (2, None if action == "move" else str(staff.id))
    card.refresh_from_db()
    assert (card.version, card.owner) == (3, colleague)
