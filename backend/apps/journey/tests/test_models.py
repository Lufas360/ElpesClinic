from datetime import UTC, datetime

import pytest
from django.contrib.auth import get_user_model
from django.db import DatabaseError, IntegrityError, connection, transaction

from apps.contacts.models import Contact
from apps.journey.models import FollowUp, JourneyCard, JourneyStage, Note, StageHistory

pytestmark = pytest.mark.django_db
NOW = datetime(2026, 9, 24, 9, 0, tzinfo=UTC)  # R-TIME reference date


@pytest.fixture
def contact():
    return Contact.objects.create(display_name="Rui Teste", source="LANDING_PAGE")


def test_the_board_has_the_seven_stages_in_order():
    assert [label for _, label in JourneyStage.choices] == [
        "Novo contacto",
        "Pendência",
        "Acompanhamento",
        "1ª consulta marcada",
        "Faltou",
        "Realizada",
        "Desistiu",
    ]


def test_a_contact_has_exactly_one_card(contact):
    card = JourneyCard.objects.create(contact=contact)

    assert card.stage == JourneyStage.NOVO_CONTACTO
    with pytest.raises(IntegrityError):
        JourneyCard.objects.create(contact=contact)


def test_stage_history_versions_are_unique_and_append_only(contact):
    card = JourneyCard.objects.create(contact=contact)
    entry = StageHistory.objects.create(
        card=card, card_version=1, to_stage="NOVO_CONTACTO", source="LEAD_INTAKE"
    )

    with pytest.raises(ValueError):
        entry.save()
    with pytest.raises(ValueError):
        entry.delete()
    for write in ("update", "delete"):
        rows = StageHistory.objects.filter(id=entry.id)
        with transaction.atomic(), pytest.raises(DatabaseError, match="append-only"):
            if write == "update":
                rows.update(reason="alterado")
            else:
                rows.delete()
    with pytest.raises(IntegrityError):
        StageHistory.objects.create(
            card=card, card_version=1, to_stage="PENDENCIA", source="MANUAL"
        )


@pytest.mark.parametrize(
    ("state", "completed", "valid"),
    [("DONE", False, False), ("OPEN", True, False), ("OPEN", False, True), ("DONE", True, True)],
)
def test_follow_up_completion_matches_its_state(contact, state, completed, valid):
    owner = get_user_model().objects.create_user(username="rececao")

    def create():
        return FollowUp.objects.create(
            contact=contact,
            title="Ligar",
            due_at=NOW,
            owner=owner,
            created_by=owner,
            waiting_on="CLINIC",
            state=state,
            completed_at=NOW if completed else None,
        )

    if valid:
        assert create().state == state
    else:
        with transaction.atomic(), pytest.raises(IntegrityError):
            create()


def test_note_body_is_encrypted(contact):
    author = get_user_model().objects.create_user(username="rececao")
    Note.objects.create(contact=contact, author=author, body="Prefere ser contactada à tarde")

    with connection.cursor() as cursor:
        cursor.execute("SELECT body FROM journey_note")
        assert b"tarde" not in bytes(cursor.fetchone()[0])
    assert Note.objects.get().body == "Prefere ser contactada à tarde"
