from django.db import migrations
from django.db.models import Q

EARLIER = ("NOVO_CONTACTO", "PENDENCIA", "ACOMPANHAMENTO")
BOOKED = "PRIMEIRA_CONSULTA_MARCADA"


def mark_what_google_has(apps, schema_editor):
    """A booking was marked when it was reserved, so one that Google refused kept the mark and the
    next one went without it and moved no card. Now a booking is marked when Google takes it. Go
    through everyone's bookings again in that order, with the rule as it is now."""
    Appointment = apps.get_model("scheduling", "Appointment")
    JourneyCard = apps.get_model("journey", "JourneyCard")
    for card in JourneyCard.objects.filter(contact__appointments__isnull=False).distinct():
        theirs = Appointment.objects.filter(contact_id=card.contact_id)
        first_ones = first_consultations(card, theirs.prefetch_related("history"))
        ids = [booking.id for booking in first_ones]
        theirs.exclude(id__in=ids).update(is_first_consultation=False)
        theirs.filter(id__in=ids).update(is_first_consultation=True)
        active = first_ones[-1] if first_ones and first_ones[-1].state != "CANCELLED" else None
        move_card(card, active, ids)


def first_consultations(card, bookings):
    """Those that were the first when Google took them. Only the last of them can still be on."""
    outcomes = [event for booking in bookings if (event := outcome(booking))]
    taken = [(event, booking) for booking in bookings if (event := taken_by_google(booking))]
    first_ones = []
    for event, booking in sorted(taken, key=lambda pair: (pair[0].occurred_at, pair[1].id)):
        moment, last = event.occurred_at, first_ones[-1] if first_ones else None
        if last and (last.state != "CANCELLED" or (last.cancelled_at or moment) > moment):
            continue
        if any(earlier.occurred_at < moment for earlier in outcomes):
            continue
        if stage_at(card, moment, booking.id) in (*EARLIER, BOOKED):
            first_ones.append(booking)
    return first_ones


def taken_by_google(booking):
    """When Google first had it, unless it was there before the app knew it."""
    event = earliest(booking, "CREATED", "EXPORTED_TO_GOOGLE")
    return None if event and event.reason.startswith("Importada") else event


def outcome(booking):
    return earliest(booking, "ATTENDANCE_RECORDED")


def earliest(booking, *types):
    events = [event for event in booking.history.all() if event.event_type in types]
    return min(events, key=lambda event: event.occurred_at, default=None)


def stage_at(card, moment, booking_id=None):
    after = Q(occurred_at__gt=moment)
    if booking_id is not None:
        after |= Q(occurred_at=moment, appointment_id=booking_id, from_stage__isnull=False)
    later = card.history.filter(after).order_by("card_version").first()
    return later.from_stage if later else card.stage


def _append_step(card, stage, *, source, appointment_id, actor_id, reason, occurred_at):
    previous, card.stage = card.stage, stage
    card.stage_entered_at = max(card.stage_entered_at, occurred_at)
    card.withdrawal_reason = reason if stage == "DESISTIU" else ""
    card.version += 1
    card.save()
    card.history.create(
        card_version=card.version,
        from_stage=previous,
        to_stage=stage,
        source=source,
        appointment_id=appointment_id,
        actor_id=actor_id,
        reason=reason,
        occurred_at=card.stage_entered_at,
    )


def move_card(card, booking, first_ids=()):
    """The steps it missed, as services take them now: booked, then the outcome. Not if someone has
    moved the card since; a step that the old rule took for another booking doesn't count. Someone
    who has been to any consultation stays in Realizada."""
    steps = card.history.order_by("card_version")
    by_hand = steps.filter(appointment=None).last()
    counted = steps.filter(Q(appointment=None) | Q(appointment_id__in=first_ids)).last()
    last_step = steps.last()
    polluted = last_step is not None and last_step.appointment_id not in (None, *first_ids)
    reached = counted.to_stage if counted else EARLIER[0]
    events = (taken_by_google(booking), outcome(booking)) if booking is not None else ()
    for event in events:
        if event is None or (by_hand and by_hand.occurred_at > event.occurred_at):
            continue
        stage = {"ATTENDED": "REALIZADA", "NO_SHOW": "FALTOU"}.get(event.state, BOOKED)
        if reached not in (EARLIER if stage == BOOKED else (BOOKED,)):
            continue
        reached = stage
        if card.stage in (stage, "REALIZADA"):
            continue
        _append_step(
            card,
            stage,
            source="MANUAL" if stage == BOOKED else "ATTENDANCE",
            appointment_id=booking.id,
            actor_id=event.actor_id,
            reason="Marcação da primeira consulta." if stage == BOOKED else "",
            occurred_at=event.occurred_at,
        )
    if polluted and card.stage not in (reached, "REALIZADA"):
        _append_step(
            card,
            reached,
            source="MANUAL",
            appointment_id=None,
            actor_id=counted.actor_id if counted else None,
            reason=counted.reason if counted and reached == "DESISTIU" else "",
            occurred_at=counted.occurred_at if counted else card.stage_entered_at,
        )


class Migration(migrations.Migration):
    dependencies = [
        ("scheduling", "0009_notification_attempt_states"),
        ("journey", "0002_stagehistory_appointment_and_more"),
    ]

    operations = [migrations.RunPython(mark_what_google_has, migrations.RunPython.noop)]
