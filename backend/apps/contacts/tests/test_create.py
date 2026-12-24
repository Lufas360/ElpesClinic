"""Creating a contact once, however often the page has to ask (RF-02, RNF-03); fictional data."""

import uuid

import pytest
from django.db import transaction

from apps.contacts.models import Contact
from apps.contacts.services import create_contact, update_contact
from apps.core.models import AuditEvent
from apps.core.tests.races import at_once, finish, in_thread, is_blocked
from apps.journey.models import ClinicService, StageHistory

pytestmark = pytest.mark.django_db

DETAILS = {"display_name": "Rui Fictício", "phone": "912 345 678", "source": "WHATSAPP"}


def create(client, contact_id, **changes):
    return client.post(
        "/api/v1/contacts",
        {"id": str(contact_id), **DETAILS, **changes},
        content_type="application/json",
    )


def test_repeating_a_request_whose_answer_was_lost_makes_one_contact(staff_client):
    contact_id = uuid.uuid4()
    first = create(staff_client, contact_id)

    again = create(staff_client, contact_id)

    assert (first.status_code, first.json()["id"]) == (201, str(contact_id))
    assert (again.status_code, again.json()) == (201, first.json())
    assert Contact.objects.count() == StageHistory.objects.count() == 1
    assert AuditEvent.objects.filter(action="CREATE").count() == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"display_name": "Outro Fictício"},
        {"phone": "912 345 679"},
        {"email": "a@example.invalid"},
        {"source": "MANUAL"},
    ],
)
def test_the_same_id_for_someone_else_conflicts(staff_client, changes):
    contact_id = uuid.uuid4()
    created = create(staff_client, contact_id).json()

    assert create(staff_client, contact_id, **changes).status_code == 409

    assert staff_client.get(f"/api/v1/contacts/{contact_id}").json() == created


def test_a_colleague_who_signed_in_since_can_confirm_it(staff_client, admin):
    contact_id = uuid.uuid4()
    first = create(staff_client, contact_id)
    staff_client.force_login(admin)

    again = create(staff_client, contact_id)

    assert (again.status_code, again.json()) == (201, first.json())
    assert Contact.objects.count() == 1


def test_the_same_id_with_another_interest_conflicts(staff_client):
    asked, other = (
        ClinicService.objects.create(code=code, label=code).id for code in ("avaliacao", "laser")
    )
    contact_id = uuid.uuid4()
    for interest, answer in ((asked, 201), (asked, 201), (other, 409)):
        response = create(staff_client, contact_id, service_of_interest=str(interest))
        assert response.status_code == answer
    assert create(staff_client, contact_id).status_code == 409


def test_a_repeated_request_is_told_by_what_it_asked_not_by_what_the_contact_is_now(
    staff, staff_client
):
    contact_id = uuid.uuid4()
    create(staff_client, contact_id)
    contact = Contact.objects.get(pk=contact_id)
    renamed = {"display_name": "Rui Fictício Sousa"}
    update_contact(contact=contact, expected_version=1, actor=staff, changes=renamed)

    again, other = create(staff_client, contact_id), create(staff_client, contact_id, **renamed)

    assert (again.status_code, again.json()["display_name"]) == (201, "Rui Fictício Sousa")
    assert other.status_code == 409
    assert Contact.objects.count() == 1


def test_a_repeated_request_is_confirmed_after_its_interest_was_retired(staff_client):
    service = ClinicService.objects.create(code="avaliacao", label="Consulta de avaliação")
    contact_id, interest = uuid.uuid4(), {"service_of_interest": str(service.id)}
    first = create(staff_client, contact_id, **interest)
    ClinicService.objects.update(is_active=False)

    assert create(staff_client, contact_id, **interest).json() == first.json()

    someone_else = create(staff_client, uuid.uuid4(), **interest)
    assert someone_else.status_code == 400
    assert someone_else.json()["error"]["details"] == {
        "service_of_interest": ["Este interesse já não está disponível."]
    }
    assert Contact.objects.count() == 1


def retired_while_waiting(**details):
    """Someone with the same phone is being saved while the interest is retired."""
    service = ClinicService.objects.create(code="laser", label="Laser")
    with transaction.atomic():
        create_contact(display_name="Ana Fictícia", source="MANUAL", phone="+351912345678")
        thread, pid, outcome = in_thread(
            lambda: create_contact(
                display_name="Rui Fictício",
                phone="+351912345678",
                service_of_interest=service,
                **details,
            )
        )
        assert is_blocked(pid)
        ClinicService.objects.update(is_active=False)
    finish(thread)
    return outcome[0]


@pytest.mark.django_db(transaction=True)
def test_an_interest_retired_while_the_request_waits_is_refused(staff):
    refusal = retired_while_waiting(source="MANUAL", actor=staff)

    assert refusal.detail == {"service_of_interest": ["Este interesse já não está disponível."]}
    assert Contact.objects.count() == 1


@pytest.mark.django_db(transaction=True)
def test_a_website_lead_is_kept_without_an_interest_retired_meanwhile():
    contact = retired_while_waiting(source="WEBSITE_FORM")

    assert contact.journey_card.service_of_interest is None


@pytest.mark.django_db(transaction=True)
def test_retiring_an_interest_waits_for_the_contact_being_saved_with_it(staff):
    service = ClinicService.objects.create(code="laser", label="Laser")
    with transaction.atomic():
        contact = create_contact(
            display_name="Ana Fictícia", source="MANUAL", service_of_interest=service, actor=staff
        )
        thread, pid, _ = in_thread(lambda: ClinicService.objects.update(is_active=False))
        assert is_blocked(pid)

    finish(thread)
    assert contact.journey_card.service_of_interest == service


def test_a_repeated_request_for_someone_merged_since_gives_the_contact_that_stayed(staff_client):
    kept = create_contact(display_name="Rui", source="MANUAL")
    contact_id = uuid.uuid4()
    create(staff_client, contact_id)
    Contact.objects.filter(pk=contact_id).update(merged_into=kept)

    again = create(staff_client, contact_id)

    assert (again.status_code, again.json()["id"]) == (201, str(kept.id))


def test_the_audit_of_a_repeatable_request_does_not_say_what_it_asked(staff_client):
    create(staff_client, uuid.uuid4(), email="rui@example.invalid")

    (created,) = AuditEvent.objects.filter(entity_type="contacts.contact", action="CREATE")

    nothing, asked = created.changes.pop("request")
    assert (nothing, len(asked), created.changes) == (None, 64, {})


def test_the_id_of_a_contact_someone_else_created_conflicts(staff_client):
    details = {**DETAILS, "phone": "+351912345678"}
    contact = create_contact(**details)  # a website lead: nobody on the team created it

    assert create(staff_client, contact.id).status_code == 409
    assert Contact.objects.count() == 1


@pytest.mark.django_db(transaction=True)
def test_the_same_request_twice_at_once_makes_one_contact(staff):
    contact_id = uuid.uuid4()

    def work():
        return create_contact(
            contact_id=contact_id, display_name="Rui Fictício", source="MANUAL", actor=staff
        )

    assert [contact.id for contact in at_once(work, work)] == [contact_id, contact_id]
    assert Contact.objects.count() == 1
