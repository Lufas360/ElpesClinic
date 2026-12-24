"""Fictional contacts for the existing staff lookup used by messaging."""

import pytest
from django.utils import timezone

from apps.contacts.models import ANONYMIZED_NAME, Contact
from apps.contacts.selectors import search_contacts

pytestmark = pytest.mark.django_db


def make_contact(name="Contacto fictício", **fields):
    return Contact.objects.create(display_name=name, source="MANUAL", **fields)


def test_search_omits_unavailable_contacts_and_orders_equal_names_stably():
    first = make_contact("Alfa fictício")
    second = make_contact("Alfa fictício")
    last = make_contact("Zulu fictício")
    make_contact(archived_at=timezone.now())
    make_contact(merged_into=first)
    make_contact(ANONYMIZED_NAME, anonymized_at=timezone.now())

    assert list(search_contacts()) == sorted([first, second], key=lambda c: c.id) + [last]


def test_someone_just_added_comes_first_among_those_a_search_finds(staff_client):
    same_name = [make_contact("Ana Fictícia") for _ in range(25)]
    added = max(same_name, key=lambda contact: contact.id)
    make_contact("Rui Fictício")

    def found(**query):
        query = {"first": str(added.id), "page_size": 20, **query}
        response = staff_client.get("/api/v1/contacts", query)
        return [contact["id"] for contact in response.json()["results"]]

    pages = [found(q="Ana Fictícia", page=page) for page in (1, 2)]
    assert pages[0][0] == str(added.id)
    assert [len(page) for page in pages] == [20, 5]
    assert {*pages[0], *pages[1]} == {str(contact.id) for contact in same_name}
    assert str(added.id) not in found(q="Rui")
    assert staff_client.get("/api/v1/contacts", {"first": "ana"}).status_code == 400


def test_archived_flag_does_not_restore_merged_or_anonymized_contacts():
    archived = make_contact(archived_at=timezone.now())
    make_contact(merged_into=archived)
    make_contact(ANONYMIZED_NAME, anonymized_at=timezone.now())

    assert list(search_contacts(include_archived=True)) == [archived]


@pytest.mark.parametrize("query", ["exemplo", " EXEMPLO ", "Utilizador Exemplo"])
def test_search_matches_names_case_insensitively(query):
    match = make_contact("Utilizador Exemplo fictício")
    make_contact("Outro fictício")

    assert list(search_contacts(query=query)) == [match]


@pytest.mark.parametrize("query", ["910 000 001", "+351910000001"])
def test_phone_lookup_uses_the_canonical_exact_value(query):
    match = make_contact(phone="+351910000001")
    make_contact(phone="+351910000002")

    assert list(search_contacts(query=query)) == [match]
    assert not search_contacts(query="910000").exists()


def test_email_lookup_is_normalized_exact_and_not_a_plaintext_substring():
    match = make_contact(email="fictional@example.invalid")
    make_contact(email="different@example.invalid")

    assert list(search_contacts(query=" FICTIONAL@EXAMPLE.INVALID ")) == [match]
    assert not search_contacts(query="example.invalid").exists()


@pytest.mark.parametrize("query", ["%", "_", "' OR 1=1 --", "no such fictional contact"])
def test_unmatched_and_sql_like_queries_do_not_expand_results(query):
    make_contact()

    assert not search_contacts(query=query).exists()


def test_staff_lookup_is_paginated_and_never_exposes_sensitive_fields(staff_client):
    match = make_contact("Alfa fictício", citizen_card="0000", address="Morada fictícia")
    make_contact("Beta fictício")

    response = staff_client.get("/api/v1/contacts", {"q": "fictício", "page_size": 1})

    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 2
    assert body["next"] is not None
    assert len(body["results"]) == 1
    assert body["results"][0]["id"] == str(match.id)
    assert not {"citizen_card", "address", "phone_index", "email_index"} & set(body["results"][0])


def test_lookup_requires_authentication(client):
    assert client.get("/api/v1/contacts", {"q": "fictício"}).status_code == 401
