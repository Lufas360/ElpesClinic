"""Editing a contact and the citizen card number (RF-03, RF-04, RF-22, RNF-09); fictional data."""

import json

import pytest
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.contacts.models import ANONYMIZED_NAME, Contact, DuplicateCandidate
from apps.contacts.services import create_contact, reveal_citizen_card, update_contact
from apps.contacts.tests.private import citizen_card_unread
from apps.core.models import AuditEvent
from apps.core.tests.races import at_once, finish, in_thread, is_blocked
from apps.journey.models import JourneyCard

pytestmark = pytest.mark.django_db

HIDDEN = ["[REDACTED]", "[REDACTED]"]


def edit(client, contact, version=1, **changes):
    return client.patch(
        f"/api/v1/contacts/{contact.id}",
        {"version": version, **changes},
        content_type="application/json",
    )


def edits(contact):
    return AuditEvent.objects.filter(entity_id=contact.id, action="UPDATE")


def test_an_edit_saves_only_what_was_sent(staff_client, staff, contact):
    """The form sends the name too; the audit leaves out what stayed the same."""
    changes = {"phone": "912 345 678", "email": " Ana@Example.Invalid "}
    response = edit(staff_client, contact, display_name="Ana Teste", **changes)

    assert response.status_code == 200
    body = response.json()
    assert (body["display_name"], body["phone"], body["email"], body["version"]) == (
        "Ana Teste",
        "+351912345678",
        "ana@example.invalid",
        2,
    )
    found = staff_client.get("/api/v1/contacts", {"q": "912345678"}).json()["results"]
    assert [row["id"] for row in found] == [str(contact.id)]
    (audit,) = edits(contact)
    assert (audit.actor_id, audit.changes) == (staff.id, {"phone": HIDDEN, "email": HIDDEN})


def test_the_audit_names_the_fields_but_never_their_values(admin_client, contact):
    changes = {
        "display_name": "Ana Fictícia",
        "phone": "+351912345678",
        "email": "ana@example.invalid",
        "address": "Rua de Exemplo, 1",
        "citizen_card": "00000001",
    }

    assert edit(admin_client, contact, **changes).status_code == 200

    (audit,) = edits(contact)
    assert audit.changes == {field: HIDDEN for field in changes}
    assert not any(value in json.dumps(audit.changes) for value in [*changes.values(), "Ana Teste"])


def test_saving_the_same_values_changes_nothing(staff_client, contact):
    response = edit(staff_client, contact, display_name="Ana Teste", phone="910 000 001")

    assert response.status_code == 200
    assert response.json()["version"] == 1
    assert not edits(contact).exists()


def test_a_field_can_be_cleared(staff_client, contact):
    assert edit(staff_client, contact, phone=None).json()["phone"] is None

    contact.refresh_from_db()
    assert (contact.phone, contact.phone_index) == (None, None)


@pytest.mark.parametrize(
    "changes",
    [
        {"display_name": " "},
        {"phone": "12"},
        {"email": "sem-arroba"},
        {"address": "x" * 501},
        {"citizen_card": " "},
        {"citizen_card": "x" * 31},
    ],
)
def test_invalid_values_are_field_errors_and_nothing_is_saved(admin_client, contact, changes):
    response = edit(admin_client, contact, **changes)

    assert response.status_code == 400
    assert set(response.json()["error"]["details"]) == set(changes)
    assert not edits(contact).exists()


def test_the_second_of_two_editors_is_told_and_nothing_is_lost(staff_client, contact):
    assert edit(staff_client, contact, display_name="Ana Fictícia").status_code == 200

    response = edit(staff_client, contact, display_name="Ana Inventada")

    assert response.status_code == 409
    contact.refresh_from_db()
    assert (contact.display_name, contact.version) == ("Ana Fictícia", 2)


@pytest.mark.django_db(transaction=True)
def test_two_people_saving_at_the_same_moment_never_overwrite_each_other(contact, staff):
    def save(**changes):
        return update_contact(contact=contact, expected_version=1, actor=staff, changes=changes)

    outcomes = at_once(
        lambda: save(display_name="Ana Fictícia"), lambda: save(email="ana@example.invalid")
    )

    assert sorted(type(outcome).__name__ for outcome in outcomes) == ["ConflictError", "Contact"]
    contact.refresh_from_db()
    changed = [contact.display_name == "Ana Fictícia", contact.email == "ana@example.invalid"]
    assert (sorted(changed), contact.version) == ([False, True], 2)


@pytest.mark.parametrize("how", ["archived", "merged", "anonymized"])
def test_a_contact_that_left_the_list_cannot_be_edited(staff_client, how):
    gone = Contact.objects.create(
        display_name=ANONYMIZED_NAME,
        source="MANUAL",
        archived_at=timezone.now() if how == "archived" else None,
        anonymized_at=timezone.now() if how == "anonymized" else None,
        merged_into=(
            Contact.objects.create(display_name="Ana Teste", source="MANUAL")
            if how == "merged"
            else None
        ),
    )

    response = edit(staff_client, gone, phone="912 345 678")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "contact_unavailable"
    gone.refresh_from_db()
    assert (gone.phone, gone.version) == (None, 1)


@pytest.mark.parametrize(
    "field, value, reason",
    [("phone", "+351912345678", "PHONE"), ("email", "ana@example.invalid", "EMAIL")],
)
def test_what_someone_else_has_is_saved_and_only_flagged(staff_client, field, value, reason):
    first = create_contact(display_name="Ana Fictícia", source="MANUAL", **{field: value})
    other = create_contact(display_name="Outra Fictícia", source="MANUAL")

    response = edit(staff_client, other, **{field: value})

    assert (response.status_code, response.json()[field]) == (200, value)
    candidate = DuplicateCandidate.objects.get()
    assert {candidate.contact_a_id, candidate.contact_b_id} == {first.id, other.id}
    assert (candidate.state, candidate.reasons) == ("OPEN", [reason])
    assert not Contact.objects.filter(merged_into__isnull=False).exists()


def test_a_flagged_pair_says_what_they_share_now(staff_client):
    """An edit can add a second match, or remove one of two (RF-04)."""
    shared = {"phone": "+351912345678", "email": "ana@example.invalid"}
    create_contact(display_name="Ana Fictícia", source="MANUAL", **shared)
    other = create_contact(display_name="Outra", source="MANUAL", email=shared["email"])
    assert DuplicateCandidate.objects.get().reasons == ["EMAIL"]

    assert edit(staff_client, other, phone=shared["phone"]).status_code == 200
    assert DuplicateCandidate.objects.get().reasons == ["PHONE", "EMAIL"]

    assert edit(staff_client, other, version=2, email="outra@example.invalid").status_code == 200
    assert DuplicateCandidate.objects.get().reasons == ["PHONE"]


@pytest.mark.parametrize("phone", [None, "+351912345679"], ids=["cleared", "of someone else"])
def test_a_pair_that_an_edit_sets_apart_shares_nothing_any_more(staff_client, phone):
    first, other, third = (
        create_contact(display_name=name, source="MANUAL", phone=number)
        for name, number in (("A", "+351912345678"), ("B", "+351912345678"), ("C", "+351912345679"))
    )

    assert edit(staff_client, other, phone=phone).status_code == 200

    def reasons(someone):
        both = Q(contact_a__in=[someone, other], contact_b__in=[someone, other])
        return list(DuplicateCandidate.objects.filter(both).values_list("reasons", flat=True))

    assert reasons(first) == [[]]
    assert reasons(third) == ([["PHONE"]] if phone else [])


def test_an_edit_keeps_other_reasons_and_what_staff_decided(staff_client):
    first = create_contact(display_name="Ana Fictícia", source="MANUAL", phone="+351912345678")
    other = create_contact(display_name="Ana F.", source="MANUAL", phone="+351912345678")
    pair = DuplicateCandidate.objects.all()
    pair.update(reasons=["PHONE", "NAME"])

    assert edit(staff_client, other, phone=None).status_code == 200
    assert pair.get().reasons == ["NAME"]

    pair.update(state="NOT_DUPLICATE")
    assert edit(staff_client, other, version=2, phone=first.phone).status_code == 200
    assert (pair.get().state, pair.get().reasons) == ("NOT_DUPLICATE", ["NAME"])


@pytest.mark.django_db(transaction=True)
def test_two_contacts_given_the_same_phone_at_once_are_flagged(contact, staff):
    other = create_contact(display_name="Outra Fictícia", source="MANUAL")
    phone = {"phone": "+351912345678"}

    with transaction.atomic():
        update_contact(contact=contact, expected_version=1, actor=staff, changes=phone)
        thread, pid, outcome = in_thread(
            lambda: update_contact(contact=other, expected_version=1, actor=staff, changes=phone)
        )
        assert is_blocked(pid)

    finish(thread)
    assert outcome[0].phone == phone["phone"]
    assert DuplicateCandidate.objects.count() == 1


@pytest.mark.django_db(transaction=True)
def test_a_pair_edited_at_the_same_moment_names_everything_they_share(contact, staff):
    """Each gets what the other already has, so neither edit alone sees both."""
    email = "outra@example.invalid"
    other = create_contact(display_name="Outra Fictícia", source="MANUAL", email=email)

    def give(someone, **changes):
        return update_contact(contact=someone, expected_version=1, actor=staff, changes=changes)

    with transaction.atomic():
        give(contact, email=email)
        thread, pid, _ = in_thread(lambda: give(other, phone=contact.phone))
        assert is_blocked(pid)

    finish(thread)
    assert DuplicateCandidate.objects.get().reasons == ["PHONE", "EMAIL"]


def test_staff_read_the_address_an_administrator_saves(staff_client, admin, contact):
    address = "Rua de Exemplo, 1"
    update_contact(contact=contact, expected_version=1, actor=admin, changes={"address": address})

    assert staff_client.get(f"/api/v1/contacts/{contact.id}").json()["address"] == address


def test_an_administrator_stores_reveals_and_deletes_the_citizen_card(admin_client, contact):
    stored = edit(admin_client, contact, citizen_card="00000001")
    assert (stored.status_code, stored.json()["has_citizen_card"]) == (200, True)
    assert "citizen_card" not in stored.json()

    for seen in (1, 2):  # every time, not only the first
        revealed = admin_client.post(
            f"/api/v1/contacts/{contact.id}/citizen-card", REMOTE_ADDR="192.0.2.7"
        )
        assert (revealed.status_code, revealed.json()) == (200, {"citizen_card": "00000001"})
        events = AuditEvent.objects.filter(entity_id=contact.id, action="VIEW_SENSITIVE")
        assert [(event.actor.username, event.ip_address, event.changes) for event in events] == [
            ("direcao", "192.0.2.7", {})
        ] * seen

    deleted = edit(admin_client, contact, version=2, citizen_card=None)
    assert (deleted.status_code, deleted.json()["has_citizen_card"]) == (200, False)


def test_only_administrators_reveal_it_whatever_calls_the_service(staff, contact):
    with pytest.raises(PermissionDenied):
        reveal_citizen_card(contact=contact, actor=staff, ip_address=None)

    assert not AuditEvent.objects.filter(action="VIEW_SENSITIVE").exists()


@pytest.mark.parametrize("field, value", [("citizen_card", "00000001"), ("address", "Rua, 1")])
def test_only_administrators_change_it_or_the_address_whatever_calls_the_service(
    staff, staff_client, contact, field, value
):
    """rgpd-tecnico.md §2: staff read the address, and never see the card number."""
    with pytest.raises(PermissionDenied):
        update_contact(contact=contact, expected_version=1, actor=staff, changes={field: value})

    assert edit(staff_client, contact, **{field: value}).status_code == 403
    stored = Contact.objects.values_list("citizen_card", "address", "version").get()
    assert stored == ("0000", None, 1)


def test_nothing_but_the_reveal_reads_the_citizen_card(staff_client, admin, contact):
    """Not even looking for contacts that share a phone (RF-04)."""
    other = Contact.objects.create(display_name="Outra Fictícia", source="MANUAL")
    phone = {"phone": "910 000 001"}
    url = f"/api/v1/contacts/{contact.id}"
    with citizen_card_unread():
        responses = [
            staff_client.get("/api/v1/contacts"),
            staff_client.get(url),
            staff_client.get(f"{url}/record"),
            staff_client.get(f"{url}/consents"),
            edit(staff_client, contact, display_name="Ana Fictícia"),
            edit(staff_client, other, **phone),
            staff_client.post(
                "/api/v1/contacts",
                {"display_name": "Rui Fictício", **phone},
                content_type="application/json",
            ),
        ]
        number = {"citizen_card": "00000001"}
        update_contact(contact=contact, expected_version=2, actor=admin, changes=number)

    assert [response.status_code for response in responses] == [200] * 6 + [201]
    assert DuplicateCandidate.objects.count() == 3


def test_a_contact_is_loaded_without_its_citizen_card(contact):
    """Also when it is reached through another record, or locked."""
    card = JourneyCard.objects.get(contact=contact)
    with citizen_card_unread():
        loaded = [
            Contact.objects.get(id=contact.id),
            Contact.objects.select_for_update().get(id=contact.id),
            card.contact,
        ]

    assert loaded == [contact] * 3
    for person in loaded:
        with pytest.raises(ValueError, match="reveal_citizen_card"):
            person.citizen_card  # noqa: B018


def test_direct_update_normalizes_and_validates_phone_and_email(contact, staff):
    other = create_contact(display_name="Outra Fictícia", source="MANUAL", phone="+351912345678")

    unchanged = update_contact(
        contact=contact,
        expected_version=1,
        actor=staff,
        changes={"phone": "910 000 001"},
    )
    assert unchanged.version == 1
    assert not edits(contact).exists()

    updated = update_contact(
        contact=contact,
        expected_version=1,
        actor=staff,
        changes={"phone": "912 345 678", "email": " Ana@Example.Invalid "},
    )
    assert (updated.phone, updated.email, updated.version) == (
        "+351912345678",
        "ana@example.invalid",
        2,
    )
    assert DuplicateCandidate.objects.filter(
        contact_a_id__in=[contact.id, other.id],
        contact_b_id__in=[contact.id, other.id],
        reasons=["PHONE"],
    ).exists()

    with pytest.raises(ValidationError) as phone_error:
        update_contact(
            contact=updated, expected_version=2, actor=staff, changes={"phone": "sem telefone"}
        )
    assert "phone" in phone_error.value.detail

    with pytest.raises(ValidationError) as email_error:
        update_contact(
            contact=updated, expected_version=2, actor=staff, changes={"email": "sem-arroba"}
        )
    assert "email" in email_error.value.detail
