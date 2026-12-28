"""Migration 0010 decides again which booking is each contact's first consultation. The old rule
marked a booking when it was reserved and moved its card when Google took it, but not when it was
exported, so the bookings and cards are written here as that rule left them."""

import uuid
from datetime import UTC, datetime, timedelta
from importlib import import_module

import pytest
import time_machine
from django.db import connection
from django.db.migrations.loader import MigrationLoader
from django.utils import timezone

from apps.journey.models import JourneyCard
from apps.journey.services import move_card
from apps.scheduling.models import Appointment, AppointmentHistory, Calendar
from apps.scheduling.services import record_attendance

pytestmark = pytest.mark.django_db

MONDAY = datetime(2026, 9, 21, 9, tzinfo=UTC)
NOVO, MARCADA, REALIZADA = "NOVO_CONTACTO", "PRIMEIRA_CONSULTA_MARCADA", "REALIZADA"


def minute(number):
    return time_machine.travel(MONDAY + timedelta(minutes=number), tick=False)


def upgrade():
    """Run the migration with the models as they were then."""
    name = "0010_first_consultation_needs_google"
    then = MigrationLoader(connection).project_state([("scheduling", name)]).apps
    import_module(f"apps.scheduling.migrations.{name}").mark_what_google_has(then, None)


@pytest.fixture
def card(contact):
    JourneyCard.objects.filter(contact=contact).update(stage_entered_at=MONDAY)
    return JourneyCard.objects.get(contact=contact)


@pytest.fixture
def reserve(contact, staff, card):
    """Add a reservation, `reserved` minutes after nine on Monday, for the next free morning."""
    calendar = Calendar.objects.create(google_calendar_id="upgrade-test", label="Clínica Teste")

    def reserve(reserved, *, marked=False):
        starts_at = datetime(2026, 9, 22 + Appointment.objects.count(), 7, tzinfo=UTC)
        with minute(reserved):
            return Appointment.objects.create(
                contact=contact,
                calendar=calendar,
                created_by=staff,
                starts_at=starts_at,
                ends_at=starts_at + timedelta(hours=1),
                is_first_consultation=marked,
                sync_state="FAILED",
                client_request_key=uuid.uuid4(),
            )

    return reserve


def google_takes(row, taken, *, how="CREATED", reason=""):
    row.google_event_id, row.sync_state = f"fictional-{row.id}", "SYNCED"
    row.save()
    with minute(taken):
        AppointmentHistory.objects.create(
            appointment=row,
            appointment_version=1,
            event_type=how,
            starts_at=row.starts_at,
            ends_at=row.ends_at,
            state=row.state,
            actor=row.created_by,
            reason=reason,
        )
    return row


def cancel(row, cancelled):
    moment = None if cancelled is None else MONDAY + timedelta(minutes=cancelled)
    Appointment.objects.filter(id=row.id).update(state="CANCELLED", cancelled_at=moment)


def attend(row, *, attended=True):
    with time_machine.travel(row.ends_at, tick=False):
        record_attendance(
            appointment=row, attended=attended, expected_version=1, actor=row.created_by
        )


def old_rule_moves(card, booked):
    """The step it wrote once Google took a marked booking."""
    card.refresh_from_db()
    with time_machine.travel(booked.history.get().occurred_at, tick=False):
        card.history.create(
            card_version=card.version + 1,
            from_stage=card.stage,
            to_stage=MARCADA,
            source="MANUAL",
            appointment=booked,
            actor=booked.created_by,
            reason="Marcação da primeira consulta.",
        )
        JourneyCard.objects.filter(id=card.id).update(
            stage=MARCADA, version=card.version + 1, stage_entered_at=timezone.now()
        )


@pytest.fixture
def refused(reserve):
    """Google refused it, but it kept the mark, so the next ones went without."""
    return reserve(1, marked=True)


def outcome(card):
    """The booking with the mark, and where the card is and got there."""
    card.refresh_from_db()
    steps = [step.to_stage for step in card.history.order_by("card_version")]
    return Appointment.objects.filter(is_first_consultation=True).first(), steps, card.stage


def test_the_next_booking_gets_the_mark_and_moves_the_card(card, refused, reserve, staff):
    booked = google_takes(reserve(2), 2)
    google_takes(reserve(3), 3)

    upgrade()
    upgrade()

    assert outcome(card) == (booked, [MARCADA], MARCADA)
    step = card.history.get()
    assert (step.from_stage, step.appointment, step.actor) == (NOVO, booked, staff)
    assert card.stage_entered_at == step.occurred_at == MONDAY + timedelta(minutes=2)
    attend(booked)
    assert outcome(card) == (booked, [MARCADA, REALIZADA], REALIZADA)


@pytest.mark.parametrize(("attended", "stage"), [(True, REALIZADA), (False, "FALTOU")])
def test_an_outcome_already_recorded_moves_it_too(card, refused, reserve, attended, stage):
    booked = google_takes(reserve(2), 2)
    attend(booked, attended=attended)

    upgrade()

    assert outcome(card) == (booked, [MARCADA, stage], stage)
    assert (card.version, card.stage_entered_at) == (3, booked.ends_at)
    assert card.history.get(to_stage=stage).source == "ATTENDANCE"


def test_a_refused_booking_that_was_exported_moves_the_card(card, refused):
    google_takes(refused, 5, how="EXPORTED_TO_GOOGLE")

    upgrade()

    assert outcome(card) == (refused, [MARCADA], MARCADA)
    assert card.stage_entered_at == MONDAY + timedelta(minutes=5)


@pytest.mark.parametrize(("exported", "first"), [(3, "refused"), (5, "booked")])
def test_the_first_that_google_had_is_the_first(card, refused, reserve, exported, first):
    booked = google_takes(reserve(4), 4)
    google_takes(refused, exported, how="EXPORTED_TO_GOOGLE")

    upgrade()

    expected = {"refused": refused, "booked": booked}[first]
    assert outcome(card) == (expected, [MARCADA], MARCADA)
    assert Appointment.objects.filter(is_first_consultation=True).count() == 1


def test_one_that_was_exported_and_cancelled_leaves_it_to_the_next(card, refused, reserve):
    booked = google_takes(reserve(2), 2)
    google_takes(refused, 3, how="EXPORTED_TO_GOOGLE")
    cancel(refused, 4)
    reserve(5, marked=True)  # refused too

    upgrade()

    assert outcome(card) == (booked, [MARCADA], MARCADA)


@pytest.mark.parametrize("came", ["before", "after", "not yet"])
def test_a_refused_booking_sent_again_is_not_the_first(card, refused, reserve, came):
    """With "Retomar sincronização" the old rule kept the mark on it and moved the card for it."""
    booked = google_takes(reserve(2), 2)
    in_a_week = 7 * 24 * 60
    if came == "before":
        attend(booked)
    google_takes(refused, in_a_week if came == "before" else 3)
    old_rule_moves(card, refused)
    if came == "after":
        attend(booked)

    upgrade()
    upgrade()

    assert outcome(card) == (
        (booked, [MARCADA], MARCADA)
        if came == "not yet"
        else (booked, [MARCADA, REALIZADA], REALIZADA)
    )
    last = card.history.latest("card_version")
    assert card.stage_entered_at == last.occurred_at
    if came == "before":  # no step is older than the one before it
        assert last.occurred_at == MONDAY + timedelta(minutes=in_a_week)


@pytest.mark.parametrize("came", [None, True, False])
@pytest.mark.parametrize("were_there", [True, False])
def test_the_outcome_of_a_booking_sent_again_is_not_the_first(
    card, refused, reserve, were_there, came
):
    """The old rule moved the card for it, but Google had another one by then, which is still ahead
    or has its own outcome. Who has been to a consultation stays in Realizada."""
    booked = google_takes(reserve(2), 2)
    google_takes(refused, 3)
    old_rule_moves(card, refused)
    attend(refused, attended=were_there)
    if came is not None:
        attend(booked, attended=came)
    left = [MARCADA, REALIZADA if were_there else "FALTOU"]
    assert outcome(card) == (refused, left, left[-1])

    upgrade()
    upgrade()

    own = {None: [MARCADA], True: [MARCADA, REALIZADA], False: [MARCADA, "FALTOU"]}[came]
    steps = left if were_there else left + own
    assert outcome(card) == (booked, steps, steps[-1])


def test_what_google_took_at_once_stays_as_it_is(card, reserve):
    first = google_takes(reserve(1, marked=True), 1)
    google_takes(reserve(2), 2)
    old_rule_moves(card, first)

    upgrade()

    assert outcome(card) == (first, [MARCADA], MARCADA)


def test_a_booking_the_old_rule_marked_later_gives_way_to_the_first(card, refused, reserve):
    """After the refused one was exported and cancelled, the next reservation had the mark."""
    first = google_takes(reserve(2), 2)
    google_takes(refused, 3, how="EXPORTED_TO_GOOGLE")
    cancel(refused, 4)
    later = google_takes(reserve(5, marked=True), 5)
    old_rule_moves(card, later)

    upgrade()

    assert outcome(card) == (first, [MARCADA], MARCADA)
    assert Appointment.objects.filter(is_first_consultation=True).count() == 1


@pytest.mark.parametrize(("cancelled", "next_is_first"), [(1, True), (3, False), (None, True)])
def test_a_cancelled_first_consultation_leaves_it_to_the_next(
    card, reserve, cancelled, next_is_first
):
    first = google_takes(reserve(0, marked=True), 0)
    cancel(first, cancelled)
    booked = google_takes(reserve(2), 2)  # after or before that
    old_rule_moves(card, first)

    upgrade()

    marked = Appointment.objects.filter(is_first_consultation=True)
    assert set(marked) == ({first, booked} if next_is_first else {first})


def test_the_card_follows_the_last_first_consultation(card, refused, reserve):
    cancelled = google_takes(reserve(2), 2)
    cancel(cancelled, 3)
    booked = google_takes(reserve(4), 4)
    attend(booked)

    upgrade()

    assert set(Appointment.objects.filter(is_first_consultation=True)) == {cancelled, booked}
    assert outcome(card)[1:] == ([MARCADA, REALIZADA], REALIZADA)
    assert {step.appointment for step in card.history.all()} == {booked}


def test_a_booking_after_the_card_came_back_is_the_first(card, refused, reserve, staff):
    """Google took the refused one while the card was elsewhere, so that one wasn't."""
    with minute(2):
        move_card(card=card, to_stage="FALTOU", expected_version=1, actor=staff)
    google_takes(refused, 3, how="EXPORTED_TO_GOOGLE")
    with minute(4):
        move_card(card=card, to_stage="PENDENCIA", expected_version=2, actor=staff)
    booked = google_takes(reserve(5), 5)

    upgrade()

    assert outcome(card) == (booked, ["FALTOU", "PENDENCIA", MARCADA], MARCADA)


@pytest.mark.parametrize("stage", [MARCADA, "PENDENCIA"])
def test_a_card_that_staff_moved_stays_where_it_is(card, refused, reserve, staff, stage):
    booked = google_takes(reserve(2), 2)
    with minute(1 if stage == MARCADA else 3):  # by hand, before or after Google had it
        move_card(card=card, to_stage=stage, expected_version=1, actor=staff)

    upgrade()

    assert outcome(card) == (booked, [stage], stage)


@pytest.mark.parametrize("steps", [[MARCADA, REALIZADA], ["PENDENCIA"]])
def test_an_outcome_after_staff_moved_the_card(card, refused, reserve, staff, steps):
    """It moves a card only from where staff put one whose booking hadn't moved it."""
    booked = google_takes(reserve(2), 2)
    with minute(3):
        move_card(card=card, to_stage=steps[0], expected_version=1, actor=staff)
    attend(booked)

    upgrade()

    assert outcome(card) == (booked, steps, steps[-1])


@pytest.mark.parametrize("stage", [REALIZADA, "DESISTIU"])
def test_a_card_past_the_booking_by_then_gets_no_first_consultation(
    card, refused, reserve, staff, stage
):
    """The rule for new bookings, also when staff brought the card back later."""
    with minute(2):
        move_card(card=card, to_stage=stage, expected_version=1, actor=staff, reason="Fictício.")
    google_takes(reserve(3), 3)

    upgrade()

    assert outcome(card) == (None, [stage], stage)
    move_card(card=card, to_stage="PENDENCIA", expected_version=2, actor=staff)
    Appointment.objects.filter(id=refused.id).update(is_first_consultation=True)
    upgrade()
    assert outcome(card) == (None, [stage, "PENDENCIA"], "PENDENCIA")


@pytest.mark.parametrize(("booked_day", "marked"), [(21, True), (23, False)])
def test_someone_who_had_a_consultation_by_then_has_no_first_one(
    card, refused, reserve, booked_day, marked
):
    """That one was written in Google and imported, so it isn't their first here."""
    imported = google_takes(reserve(2), 2, reason="Importada do Google Calendar.")
    attend(imported)  # on Wednesday the 23rd, at eight
    assert imported.ends_at == datetime(2026, 9, 23, 8, tzinfo=UTC)
    taken = (datetime(2026, 9, booked_day, 10, tzinfo=UTC) - MONDAY) / timedelta(minutes=1)
    booked = google_takes(reserve(taken), taken)

    upgrade()

    expected = (booked, [MARCADA], MARCADA) if marked else (None, [], NOVO)
    assert outcome(card) == expected


@pytest.mark.parametrize("other", ["refused too", "imported"])
def test_nothing_else_gets_the_mark(card, refused, reserve, other):
    row = reserve(2)
    if other == "imported":
        google_takes(row, 2, reason="Importada do Google Calendar pessoal.")

    upgrade()

    assert outcome(card) == (None, [], NOVO)
    assert timezone.now() > card.stage_entered_at == MONDAY


def test_a_booking_that_is_off_moves_no_card(card, refused, reserve):
    """It was the first consultation, but nobody is coming."""
    booked = google_takes(reserve(2), 2)
    cancel(booked, 3)

    upgrade()

    assert outcome(card) == (booked, [], NOVO)


@pytest.mark.parametrize(("moved_at", "stage"), [(1, MARCADA), (2.5, MARCADA), (2.5, "PENDENCIA")])
def test_an_old_no_show_after_a_manual_move_returns_to_where_staff_put_it(
    card, refused, reserve, staff, moved_at, stage
):
    """Staff put the card in MARCADA or PENDENCIA, then another booking's old-rule no-show moved it
    to FALTOU. The upgrade brings it back so the real first consultation works normally."""
    booked = google_takes(reserve(2), 2)
    with minute(moved_at):
        move_card(card=card, to_stage=stage, expected_version=1, actor=staff)
    google_takes(refused, 3)
    if stage != MARCADA:
        old_rule_moves(card, refused)
    attend(refused, attended=False)
    card.refresh_from_db()
    assert card.stage == "FALTOU"

    upgrade()
    upgrade()

    card.refresh_from_db()
    assert Appointment.objects.get(is_first_consultation=True) == booked
    assert card.stage == stage
    if stage == MARCADA:
        attend(booked, attended=True)
        card.refresh_from_db()
        assert card.stage == REALIZADA


@pytest.mark.parametrize(("refused_attended", "expected"), [(False, NOVO), (True, REALIZADA)])
def test_an_old_no_show_card_recovers_when_the_real_first_consultation_was_cancelled(
    card, refused, reserve, refused_attended, expected
):
    """Another booking's old-rule no-show must not leave the card stuck in FALTOU when the real
    first consultation was cancelled; someone who actually attended stays in Realizada."""
    booked = google_takes(reserve(2), 2)
    google_takes(refused, 3)
    old_rule_moves(card, refused)
    attend(refused, attended=refused_attended)
    cancel(booked, 5)

    upgrade()
    upgrade()

    card.refresh_from_db()
    assert Appointment.objects.get(is_first_consultation=True) == booked
    assert card.stage == expected


def test_same_instant_no_show_keeps_first_consultation_mark(card, reserve):
    """Seeded or frozen-clock records whose CREATED and FALTOU share a timestamp stay marked."""
    first = google_takes(reserve(1, marked=True), 1)
    old_rule_moves(card, first)
    with minute(1):
        Appointment.objects.filter(id=first.id).update(state="NO_SHOW", version=2)
        AppointmentHistory.objects.create(
            appointment=first,
            appointment_version=2,
            event_type="ATTENDANCE_RECORDED",
            starts_at=first.starts_at,
            ends_at=first.ends_at,
            state="NO_SHOW",
            actor=first.created_by,
        )
        card.refresh_from_db()
        card.history.create(
            card_version=card.version + 1,
            from_stage=MARCADA,
            to_stage="FALTOU",
            source="ATTENDANCE",
            appointment=first,
            actor=first.created_by,
        )
        JourneyCard.objects.filter(id=card.id).update(
            stage="FALTOU", version=card.version + 1, stage_entered_at=timezone.now()
        )

    upgrade()
    upgrade()

    assert outcome(card) == (first, [MARCADA, "FALTOU"], "FALTOU")
