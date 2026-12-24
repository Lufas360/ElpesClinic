from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.utils import timezone

from apps.contacts.models import Contact
from apps.contacts.selectors import open_duplicates
from apps.journey.models import ClinicService, FollowUp, JourneyCard, JourneyStage, StageHistory
from apps.messaging.models import Conversation
from apps.scheduling.models import Appointment, Calendar

LISBON = ZoneInfo("Europe/Lisbon")


@pytest.mark.django_db
def test_seed_dev_is_idempotent():
    call_command("seed_dev")
    call_command("seed_dev")

    users = get_user_model().objects.order_by("username")
    assert [(u.username, u.role) for u in users] == [("direcao", "ADMIN"), ("rececao", "STAFF")]
    assert not users[0].has_usable_password()
    assert Contact.objects.count() == 13
    assert Appointment.objects.count() == 4


@pytest.mark.django_db
def test_seed_dev_fills_every_screen():
    call_command("seed_dev")

    stages = set(JourneyCard.objects.values_list("stage", flat=True))
    assert stages == {value for value, _ in JourneyStage.choices}
    assert Conversation.objects.filter(channel_identity__link_state="LINKED").count() >= 3
    assert Conversation.objects.filter(channel_identity__link_state="UNLINKED").exists()
    assert open_duplicates().count() == 1
    assert FollowUp.objects.filter(state="OPEN").exists()
    assert all(contact.phone.startswith("+3519100001") for contact in Contact.objects.all())


@pytest.mark.django_db
def test_seed_dev_refuses_production(settings):
    settings.APP_ENV = "production"

    with pytest.raises(CommandError):
        call_command("seed_dev")

    assert not get_user_model().objects.exists()


@pytest.mark.django_db
def test_seeded_cards_have_the_history_that_explains_their_stage():
    call_command("seed_dev")

    for card in JourneyCard.objects.all():
        history = list(card.history.order_by("card_version"))
        assert history[-1].to_stage == card.stage
        assert [entry.card_version for entry in history] == list(range(1, card.version + 1))
    attendance = StageHistory.objects.filter(source="ATTENDANCE")
    assert attendance.count() == 2
    assert all(entry.appointment.is_first_consultation for entry in attendance)


@pytest.mark.django_db
def test_seeded_appointments_have_history_and_lisbon_office_hours():
    call_command("seed_dev")

    for appointment in Appointment.objects.all():
        assert appointment.history.filter(event_type="CREATED").exists()
        assert appointment.history.count() == appointment.version
        assert (appointment.sync_state, appointment.google_event_id[:4]) == ("SYNCED", "dev-")
        assert 9 <= timezone.localtime(appointment.starts_at, LISBON).hour < 18


@pytest.mark.django_db
def test_seed_dev_reuses_existing_catalog_data():
    ClinicService.objects.create(code="avaliacao", label="Consulta de avaliação")
    Calendar.objects.create(google_calendar_id="dev-clinica@example.invalid", label="Clínica")

    call_command("seed_dev")

    assert ClinicService.objects.count() == 4
    assert Contact.objects.count() == 13
