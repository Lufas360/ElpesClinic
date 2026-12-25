"""The journey board and card history reads (RF-05, RF-06); fictional records only."""

from datetime import timedelta

import pytest
import time_machine
from django.contrib.auth import get_user_model
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.contacts.models import ANONYMIZED_NAME, Contact
from apps.contacts.services import create_contact
from apps.journey.models import ClinicService, JourneyCard, JourneyStage
from apps.journey.services import move_card
from apps.messaging.models import ChannelAccount, ChannelIdentity, Conversation
from apps.scheduling.models import Appointment, Calendar

pytestmark = pytest.mark.django_db

BOARD = "/api/v1/journey/board"


def card(name, stage="NOVO_CONTACTO", *, hours=0, **fields):
    """A card that entered `stage` `hours` ago."""
    contact = create_contact(display_name=name, source=fields.pop("source", "MANUAL"))
    JourneyCard.objects.filter(contact=contact).update(
        stage=stage, stage_entered_at=timezone.now() - timedelta(hours=hours), **fields
    )
    return contact.journey_card


def names(response):
    assert response.status_code == 200
    return [row["contact_name"] for row in response.json()]


def test_the_board_lists_cards_in_stage_order_with_the_longest_waiting_first(staff_client):
    for stage in reversed(JourneyStage.values):
        card(f"{stage} recente", stage, hours=1)
        card(f"{stage} antigo", stage, hours=5)

    assert names(staff_client.get(BOARD)) == [
        f"{stage} {age}" for stage in JourneyStage.values for age in ("antigo", "recente")
    ]


def test_a_card_shows_what_the_board_needs(staff_client, staff):
    service = ClinicService.objects.create(code="avaliacao", label="Consulta de avaliação")
    with time_machine.travel(timezone.now() - timedelta(days=2), tick=False):
        row = card("Ana Teste", source="INSTAGRAM", owner=staff, service_of_interest=service)
    Contact.objects.filter(id=row.contact_id).update(last_activity_at=timezone.now())

    (shown,) = staff_client.get(BOARD).json()

    assert shown == {
        "id": str(row.id),
        "contact": str(row.contact_id),
        "contact_name": "Ana Teste",
        "contact_source": "INSTAGRAM",
        "last_activity_at": "2026-09-24T10:00:00+01:00",
        "conversation": None,
        "stage": "NOVO_CONTACTO",
        "stage_entered_at": "2026-09-22T10:00:00+01:00",
        "service_of_interest": {
            "id": str(service.id),
            "code": "avaliacao",
            "label": "Consulta de avaliação",
        },
        "owner": str(staff.id),
        "owner_name": "Equipa Receção",
        "withdrawal_reason": "",
        "version": 1,
    }


def test_a_card_leads_to_the_conversation_where_something_was_said_last(staff_client):
    account = ChannelAccount.objects.create(provider="WHATSAPP", external_account_id="1", label="W")

    def conversation(contact, sender, hours):
        identity = ChannelIdentity.objects.create(
            channel_account=account,
            external_identity_id=sender,
            contact=contact,
            link_state="LINKED",
        )
        at = hours and timezone.now() - timedelta(hours=hours)
        return Conversation.objects.create(channel_identity=identity, last_message_at=at)

    ana, rui = card("Ana Teste", hours=2).contact, card("Rui Teste", hours=1).contact
    conversation(ana, "silent", None)
    latest = conversation(ana, "latest", 1)
    conversation(ana, "older", 5)
    other = conversation(rui, "other", 9)

    shown = [row["conversation"] for row in staff_client.get(BOARD).json()]
    assert shown == [str(latest.id), str(other.id)]


def test_contacts_that_left_the_contact_list_are_not_on_the_board(staff_client):
    kept = card("Ana Teste").contact
    for name, changes in {
        "Arquivada": {"archived_at": timezone.now()},
        "Fundida": {"merged_into": kept},
        "Apagada": {"anonymized_at": timezone.now(), "display_name": ANONYMIZED_NAME},
    }.items():
        Contact.objects.filter(id=card(name).contact_id).update(**changes)

    assert names(staff_client.get(BOARD)) == ["Ana Teste"]


def test_filters_by_owner_and_service_combine(staff_client, staff):
    service = ClinicService.objects.create(code="laser", label="Laser")
    card("Dona e serviço", hours=3, owner=staff, service_of_interest=service)
    card("Só dona", hours=2, owner=staff)
    card("Só serviço", hours=1, service_of_interest=service)

    assert names(staff_client.get(BOARD, {"owner": staff.id})) == ["Dona e serviço", "Só dona"]
    assert names(staff_client.get(BOARD, {"service": service.id})) == [
        "Dona e serviço",
        "Só serviço",
    ]
    assert names(staff_client.get(BOARD, {"owner": staff.id, "service": service.id})) == [
        "Dona e serviço"
    ]


def test_a_bigger_board_costs_the_same_queries(staff_client, staff, django_assert_max_num_queries):
    service = ClinicService.objects.create(code="pele", label="Pele")
    for index in range(12):
        card(f"Contacto {index}", owner=staff, service_of_interest=service)

    with django_assert_max_num_queries(3):  # session, user, board
        assert len(staff_client.get(BOARD).json()) == 12


def test_board_and_card_requests_never_read_private_contact_data(staff_client, staff, contact):
    """Nothing here shows it, and reading the citizen card is an audited action (RNF-09)."""
    url = f"/api/v1/journey/cards/{contact.journey_card.id}"
    json = {"content_type": "application/json"}

    with CaptureQueriesContext(connection) as queries:
        responses = [
            staff_client.get(BOARD),
            staff_client.post(f"{url}/move", {"to_stage": "PENDENCIA", "version": 1}, **json),
            staff_client.patch(url, {"owner": str(staff.id), "version": 2}, **json),
            staff_client.get(f"{url}/history"),
        ]

    assert [response.status_code for response in responses] == [200] * 4
    sql = " ".join(query["sql"] for query in queries)
    assert '"contacts_contact"."display_name"' in sql
    for field in ("phone", "email", "address", "citizen_card"):
        assert f'"contacts_contact"."{field}"' not in sql


def test_history_is_newest_first_and_names_who_did_each_step(staff_client, staff):
    card("Outra Fictícia")  # has a history of its own
    colleague = get_user_model().objects.create_user(username="colega")
    with time_machine.travel(timezone.now() - timedelta(days=3), tick=False):
        row = create_contact(
            display_name="Ana Teste", source="LANDING_PAGE", stage_source="LEAD_INTAKE"
        ).journey_card
    row = move_card(card=row, to_stage="PRIMEIRA_CONSULTA_MARCADA", expected_version=1, actor=staff)
    calendar = Calendar.objects.create(google_calendar_id="c@example.invalid", label="Clínica")
    appointment = Appointment.objects.create(
        calendar=calendar,
        contact=row.contact,
        created_by=colleague,
        state="CONFIRMED",
        sync_state="SYNCED",
        google_event_id="evento-1",
        is_first_consultation=True,
        starts_at=timezone.now() - timedelta(hours=2),
        ends_at=timezone.now() - timedelta(hours=1),
        client_request_key="6f0f4e3c-0d8b-4f5e-9d53-1e1e4c1c7a11",
    )
    recorded = staff_client.post(
        f"/api/v1/appointments/{appointment.id}/attendance",
        {"attended": False, "version": appointment.version},
        content_type="application/json",
    )
    assert recorded.status_code == 200
    move_card(card=row, to_stage="DESISTIU", expected_version=3, actor=staff, reason="Adiou.")

    history = staff_client.get(f"/api/v1/journey/cards/{row.id}/history").json()

    assert [(h["from_stage"], h["to_stage"], h["source"], h["actor_name"]) for h in history] == [
        ("FALTOU", "DESISTIU", "MANUAL", "Equipa Receção"),
        ("PRIMEIRA_CONSULTA_MARCADA", "FALTOU", "ATTENDANCE", "Equipa Receção"),
        ("NOVO_CONTACTO", "PRIMEIRA_CONSULTA_MARCADA", "MANUAL", "Equipa Receção"),
        (None, "NOVO_CONTACTO", "LEAD_INTAKE", None),
    ]
    assert history[0]["reason"] == "Adiou."
    days = [step["occurred_at"][:10] for step in history]
    assert days == ["2026-09-24", "2026-09-24", "2026-09-24", "2026-09-21"]
