"""The contact list and the record every page opens (RF-02, RF-03); fictional data."""

import itertools
import uuid
from datetime import timedelta
from functools import partial

import pytest
from django.contrib.auth import get_user_model
from django.db import connection, transaction
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.accounts.services import save_google_connection
from apps.contacts.models import Contact
from apps.contacts.services import create_contact, update_contact
from apps.core.errors import DomainError
from apps.core.tests.races import after_statement, finish, in_thread, is_blocked
from apps.journey.models import ClinicService
from apps.journey.services import assign_owner, move_card
from apps.messaging.models import ChannelAccount, ChannelIdentity, Conversation, Message
from apps.scheduling.models import Appointment, Calendar

pytestmark = pytest.mark.django_db


@pytest.fixture
def service():
    return ClinicService.objects.create(code="avaliacao", label="Consulta de avaliação")


def record(client, contact):
    response = client.get(f"/api/v1/contacts/{contact.id}/record")
    assert response.status_code == 200
    return response.json()


def book(contact, staff, *, days, **where):
    starts_at = timezone.now() + timedelta(days=days)
    return Appointment.objects.create(
        contact=contact,
        created_by=staff,
        starts_at=starts_at,
        ends_at=starts_at + timedelta(minutes=45),
        client_request_key=uuid.uuid4(),
        **where,
    )


def talk(contact, provider, *, days_ago):
    account = ChannelAccount.objects.create(
        provider=provider, external_account_id=f"record-{provider}", label=provider
    )
    identity = ChannelIdentity.objects.create(
        channel_account=account,
        external_identity_id="351910000001",
        contact=contact,
        link_state="LINKED",
    )
    sent_at = timezone.now() - timedelta(days=days_ago)
    conversation = Conversation.objects.create(channel_identity=identity, last_message_at=sent_at)
    Message.objects.create(
        conversation=conversation,
        channel_account=account,
        direction="INBOUND",
        state="RECEIVED",
        body=f"Mensagem fictícia por {provider}",
        sent_at=sent_at,
    )
    return conversation


def test_the_record_shows_what_the_other_pages_show(staff_client, staff, contact):
    card = move_card(
        card=contact.journey_card, to_stage="PENDENCIA", expected_version=1, actor=staff
    )
    assign_owner(card=card, owner=staff, expected_version=2, actor=staff)
    older, newer = talk(contact, "WHATSAPP", days_ago=3), talk(contact, "INSTAGRAM", days_ago=1)
    clinic = Calendar.objects.create(google_calendar_id="c@example.invalid", label="Clínica")
    closed = Calendar.objects.create(
        google_calendar_id="a@example.invalid", label="Antiga", is_active=False
    )
    on_closed = book(contact, staff, days=-9, calendar=closed)
    attended = book(contact, staff, days=-2, calendar=clinic, state="ATTENDED")
    cancelled = book(contact, staff, days=2, calendar=clinic, state="CANCELLED")

    shown = record(staff_client, contact)

    assert shown["contact"] == staff_client.get(f"/api/v1/contacts/{contact.id}").json()
    assert [shown["card"]] == staff_client.get("/api/v1/journey/board").json()
    assert shown["card"]["stage"] == "PENDENCIA"
    inbox = staff_client.get("/api/v1/conversations").json()["results"]
    assert shown["conversations"] == inbox
    assert [(row["id"], row["last_message"]["preview"]) for row in inbox] == [
        (str(newer.id), "Mensagem fictícia por INSTAGRAM"),
        (str(older.id), "Mensagem fictícia por WHATSAPP"),
    ]
    now = timezone.now()
    span = {"start": (now - timedelta(days=10)).isoformat(), "end": (now + timedelta(days=10))}
    agenda = staff_client.get("/api/v1/appointments", span).json()
    assert [row["id"] for row in agenda] == [str(attended.id), str(cancelled.id)]
    assert shown["appointments"][0]["id"] == str(on_closed.id)
    assert shown["appointments"][1:] == agenda


def test_each_record_shows_only_that_persons_own(staff_client, staff, contact):
    other = create_contact(display_name="Rui Fictício", source="MANUAL")
    clinic = Calendar.objects.create(google_calendar_id="c@example.invalid", label="Clínica")

    for days, (person, provider) in enumerate(((contact, "WHATSAPP"), (other, "INSTAGRAM")), 1):
        talk(person, provider, days_ago=days)
        book(person, staff, days=days, calendar=clinic)

    for person in (contact, other):
        shown = record(staff_client, person)
        assert shown["card"]["id"] == str(person.journey_card.id)
        (conversation,), (appointment,) = shown["conversations"], shown["appointments"]
        assert conversation["id"] == str(
            Conversation.objects.get(channel_identity__contact=person).id
        )
        assert appointment["id"] == str(person.appointments.get().id)


def test_a_colleagues_personal_appointments_stay_private(staff_client, staff, contact):
    colleague = get_user_model().objects.create_user(username="colega", display_name="Colega")

    def personal(user):
        connection = save_google_connection(
            actor=user,
            google_subject=f"subject-{user.username}",
            account_email=f"{user.username}@example.invalid",
            refresh_token="fictional-token",
            scopes="calendar.events",
        )
        return {
            "personal_connection": connection,
            "google_subject_at_booking": connection.google_subject,
            "personal_google_calendar_id": f"{user.username}@example.invalid",
        }

    mine = book(contact, staff, days=1, **personal(staff))
    book(contact, colleague, days=2, **personal(colleague))

    assert [row["id"] for row in record(staff_client, contact)["appointments"]] == [str(mine.id)]


def test_a_busier_contact_costs_the_same_queries(staff_client, staff, contact, service):
    clinic = Calendar.objects.create(google_calendar_id="c@example.invalid", label="Clínica")

    def cost():
        with CaptureQueriesContext(connection) as queries:
            record(staff_client, contact)
        return len(queries)

    talk(contact, "WHATSAPP", days_ago=1)
    book(contact, staff, days=1, calendar=clinic, service=service)
    before = cost()
    talk(contact, "INSTAGRAM", days_ago=2)
    for days in range(2, 8):
        book(contact, staff, days=days, calendar=clinic, service=service)

    assert cost() == before


@pytest.mark.django_db(transaction=True)
def test_a_change_while_the_record_is_read_is_in_all_of_it_or_in_none(staff_client, staff, contact):
    """A colleague corrects the name at any moment: after the first statement, the second and so
    on. Every part of the record shows the name."""
    clinic = Calendar.objects.create(google_calendar_id="c@example.invalid", label="Clínica")
    talk(contact, "WHATSAPP", days_ago=1)
    book(contact, staff, days=1, calendar=clinic)

    def correct(name):
        current = Contact.objects.get(id=contact.id)
        update_contact(
            contact=current,
            expected_version=current.version,
            actor=staff,
            changes={"display_name": name},
        )

    def correct_elsewhere(name):
        thread, _, outcome = in_thread(lambda: correct(name))
        finish(thread)
        return outcome

    for moment in itertools.count(1):
        with after_statement(moment, partial(correct_elsewhere, f"Ana {moment}")) as corrected:
            shown = record(staff_client, contact)
        (talked,), (booked,) = shown["conversations"], shown["appointments"]
        names = {part["contact_name"] for part in (shown["card"], talked, booked)}
        assert names == {shown["contact"]["display_name"]}
        if not corrected:
            break
        assert corrected == [[None]]
    assert moment > 5


def test_an_archived_conversation_stays_in_the_record(staff_client, contact):
    talk(contact, "WHATSAPP", days_ago=1)
    Conversation.objects.update(state="ARCHIVED")

    assert [row["state"] for row in record(staff_client, contact)["conversations"]] == ["ARCHIVED"]


def test_the_record_needs_sign_in_and_a_known_contact(client, staff, contact):
    assert client.get(f"/api/v1/contacts/{contact.id}/record").status_code == 401

    client.force_login(staff)
    assert client.get(f"/api/v1/contacts/{uuid.uuid4()}/record").status_code == 404


def test_the_list_shows_the_interest_and_filters_by_source(staff_client, service):
    create_contact(display_name="Ana Fictícia", source="WHATSAPP", service_of_interest=service)
    create_contact(display_name="Ana Teste", source="INSTAGRAM")
    create_contact(display_name="Rui Teste", source="WHATSAPP")

    def names(**query):
        page = staff_client.get("/api/v1/contacts", query).json()
        assert page["count"] == len(page["results"])
        return [row["display_name"] for row in page["results"]]

    assert names() == ["Ana Fictícia", "Ana Teste", "Rui Teste"]
    assert names(source="WHATSAPP") == ["Ana Fictícia", "Rui Teste"]
    assert names(source="WHATSAPP", q="ana") == ["Ana Fictícia"]
    assert staff_client.get("/api/v1/contacts", {"source": "FAX"}).status_code == 400
    rows = staff_client.get("/api/v1/contacts").json()["results"]
    assert [row["service_of_interest"] for row in rows] == ["Consulta de avaliação", None, None]


def test_a_list_with_more_interests_costs_the_same_queries(staff_client):
    def cost():
        with CaptureQueriesContext(connection) as queries:
            staff_client.get("/api/v1/contacts")
        return len(queries)

    def add(index):
        interest = ClinicService.objects.create(code=f"s{index}", label=f"Serviço {index}")
        create_contact(display_name=f"C{index}", source="MANUAL", service_of_interest=interest)

    add(0)
    before = cost()
    for index in range(1, 6):
        add(index)

    assert cost() == before


def test_a_contact_is_created_with_its_interest(staff_client, service):
    def create(chosen):
        return staff_client.post(
            "/api/v1/contacts",
            {
                "display_name": "Rui Fictício",
                "service_of_interest": str(chosen.id) if chosen else None,
            },
            content_type="application/json",
        )

    created = create(service)
    assert created.status_code == 201
    (card,) = staff_client.get("/api/v1/journey/board").json()
    assert (card["contact"], card["service_of_interest"]["label"]) == (
        created.json()["id"],
        "Consulta de avaliação",
    )

    retired = ClinicService.objects.create(code="antigo", label="Antigo", is_active=False)
    assert "service_of_interest" in create(retired).json()["error"]["details"]
    with pytest.raises(DomainError) as error:
        create_contact(display_name="Sem Serviço", source="MANUAL", service_of_interest=retired)
    assert error.value.detail["code"] == "service_unavailable"
    assert not Contact.objects.filter(display_name="Sem Serviço").exists()
    assert create(None).status_code == 201  # as the form sends it when nothing is chosen


@pytest.mark.django_db(transaction=True)
def test_a_service_retired_while_creating_a_contact_is_refused(staff, service):
    with transaction.atomic():
        ClinicService.objects.select_for_update().get(id=service.id)

        def create():
            client = Client()
            client.force_login(staff)
            return client.post(
                "/api/v1/contacts",
                {"display_name": "Rui Fictício", "service_of_interest": str(service.id)},
                content_type="application/json",
            )

        thread, pid, outcome = in_thread(create)
        assert is_blocked(pid)
        ClinicService.objects.filter(id=service.id).update(is_active=False)

    finish(thread)
    assert outcome[0].status_code == 400
    assert outcome[0].json()["error"]["code"] == "service_unavailable"
    assert not Contact.objects.filter(display_name="Rui Fictício").exists()


@pytest.mark.django_db(transaction=True)
def test_retiring_a_service_waits_for_the_contact_that_chose_it(service):
    with transaction.atomic():
        create_contact(display_name="Rui Fictício", source="MANUAL", service_of_interest=service)
        thread, pid, outcome = in_thread(
            lambda: ClinicService.objects.filter(id=service.id).update(is_active=False)
        )
        assert is_blocked(pid)

    finish(thread)
    assert outcome == [1]
    assert Contact.objects.get(display_name="Rui Fictício").journey_card.service_of_interest == (
        service
    )
