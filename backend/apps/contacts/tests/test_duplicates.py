"""Listing possible duplicates and deciding on them (RF-04); fictional records only."""

import uuid
from datetime import timedelta

import pytest
import time_machine
from django.db import connection, transaction
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.contacts.models import ANONYMIZED_NAME, Contact, DuplicateCandidate
from apps.contacts.selectors import get_duplicate
from apps.contacts.services import create_contact, resolve_duplicate, update_contact
from apps.core.errors import ConflictError
from apps.core.models import AuditEvent
from apps.core.tests.races import at_once, finish, in_thread, is_blocked
from apps.journey.models import ClinicService
from apps.journey.services import add_note, move_card, set_service_of_interest

pytestmark = pytest.mark.django_db

PHONE = "+351910000010"


@pytest.fixture
def pair():
    """Ana came through the website and later wrote on Instagram, with the same phone."""
    return (
        create_contact(display_name="Ana Teste", source="LANDING_PAGE", phone=PHONE),
        create_contact(display_name="Ana T.", source="INSTAGRAM", phone=PHONE),
    )


def listed(client):
    response = client.get("/api/v1/duplicates")
    assert response.status_code == 200
    return response.json()["results"]


def the_pair():
    return get_duplicate(duplicate_id=DuplicateCandidate.objects.get().id)


def decide(client, decision, **body):
    """Answer about the only pair, from a page that shows it as it is now."""
    pair = the_pair()
    return client.post(
        f"/api/v1/duplicates/{pair.id}/resolve",
        {"decision": decision, "version": pair.version, **body},
        content_type="application/json",
    )


def edit(contact, actor, **changes):
    contact.refresh_from_db()
    update_contact(contact=contact, expected_version=contact.version, actor=actor, changes=changes)


def test_a_pair_shows_both_contacts_and_what_they_share(staff_client, staff, pair):
    with time_machine.travel(timezone.now() + timedelta(days=1), tick=False):
        add_note(contact_id=pair[0].id, body="Nota fictícia.", author=staff)

    (row,) = listed(staff_client)

    assert (row["reasons"], row["state"]) == (["PHONE"], "OPEN")
    assert row["detected_at"] == "2026-09-24T10:00:00+01:00"
    contacts = {contact["id"]: contact for contact in (row["contact_a"], row["contact_b"])}
    assert contacts[str(pair[1].id)] == {
        "id": str(pair[1].id),
        "display_name": "Ana T.",
        "phone": PHONE,
        "email": None,
        "source": "INSTAGRAM",
        "stage": "NOVO_CONTACTO",
        "service_of_interest": None,
        "last_activity_at": "2026-09-24T10:00:00+01:00",
        "version": 1,
    }
    ana = contacts[str(pair[0].id)]
    assert (ana["display_name"], ana["last_activity_at"]) == (
        "Ana Teste",
        "2026-09-25T10:00:00+01:00",
    )


def test_what_they_share_follows_later_edits(staff_client, staff, pair):
    first, second = pair
    for contact in pair:
        edit(contact, staff, email="ana@example.invalid")
    assert listed(staff_client)[0]["reasons"] == ["PHONE", "EMAIL"]

    edit(second, staff, phone="+351910000011")
    assert listed(staff_client)[0]["reasons"] == ["EMAIL"]

    edit(first, staff, email=None)
    assert listed(staff_client) == []


def test_a_pair_is_shown_as_it_was_found(staff_client, staff, pair):
    """Also when a colleague gives one of them another phone while the list is being read."""
    corrections = [lambda: edit(pair[1], staff, phone="+351910000011")]

    def correct_once_the_pairs_are_read(execute, sql, *args):
        result = execute(sql, *args)
        if "contacts_duplicatecandidate" in sql and "COUNT(" not in sql and corrections:
            corrections.pop()()
        return result

    with connection.execute_wrapper(correct_once_the_pairs_are_read):
        (row,) = listed(staff_client)

    assert corrections == []
    assert row["reasons"] == ["PHONE"]
    assert row["contact_a"]["phone"] == row["contact_b"]["phone"] == PHONE
    assert listed(staff_client) == []


@pytest.mark.django_db(transaction=True)
def test_what_two_edits_at_once_made_them_share_is_all_listed(staff_client, staff):
    """Each edit sees the other contact as it was before."""
    first = create_contact(
        display_name="Ana", source="MANUAL", phone="+351910000011", email="ana@example.invalid"
    )
    second = create_contact(display_name="Ana T.", source="MANUAL", phone=PHONE)

    with transaction.atomic():
        edit(first, staff, phone=PHONE)
        thread, pid, _ = in_thread(lambda: edit(second, staff, email="ana@example.invalid"))
        assert is_blocked(pid)

    finish(thread)
    assert listed(staff_client)[0]["reasons"] == ["PHONE", "EMAIL"]


def test_the_newest_pair_comes_first(staff_client, pair):
    with time_machine.travel(timezone.now() + timedelta(hours=1), tick=False):
        newer = [
            create_contact(display_name="Rui Fictício", source="MANUAL", phone="+351910000012")
            for _ in range(2)
        ]

    first, second = (
        {row["contact_a"]["id"], row["contact_b"]["id"]} for row in listed(staff_client)
    )
    assert (first, second) == ({str(c.id) for c in newer}, {str(c.id) for c in pair})


@pytest.mark.parametrize("how", ["archived", "merged", "anonymized"])
def test_people_who_left_the_contact_list_are_not_in_it(staff_client, pair, how):
    Contact.objects.filter(id=pair[1].id).update(
        **{
            "archived": {"archived_at": timezone.now()},
            "merged": {"merged_into": Contact.objects.create(display_name="C", source="MANUAL")},
            "anonymized": {
                "anonymized_at": timezone.now(),
                "display_name": ANONYMIZED_NAME,
                "phone": None,
                "phone_index": None,
            },
        }[how]
    )

    assert listed(staff_client) == []
    assert decide(staff_client, "NOT_DUPLICATE").status_code == 409


def test_a_longer_list_costs_the_same_and_reads_no_citizen_card(staff_client):
    for _ in range(4):  # six pairs
        create_contact(display_name="Família Fictícia", source="MANUAL", phone=PHONE)

    with CaptureQueriesContext(connection) as queries:
        assert len(listed(staff_client)) == 6

    assert len(queries) <= 4  # session, user, count and pairs
    assert "citizen_card" not in " ".join(query["sql"] for query in queries)


def test_two_different_people_stay_as_they_are(staff_client, staff, pair):
    before = list(Contact.objects.order_by("id").values())

    response = decide(staff_client, "NOT_DUPLICATE")

    assert (response.status_code, response.json()["state"]) == (200, "NOT_DUPLICATE")
    assert list(Contact.objects.order_by("id").values()) == before
    assert listed(staff_client) == []
    candidate = DuplicateCandidate.objects.get()
    assert (candidate.decided_by, candidate.decided_at) == (staff, timezone.now())
    audit = AuditEvent.objects.get(entity_id=candidate.id)
    assert (audit.actor, audit.changes) == (staff, {"state": ["OPEN", "NOT_DUPLICATE"]})

    # The phone they share is typed again later, then an email too: the answer still stands.
    edit(pair[1], staff, phone=None)
    edit(pair[1], staff, phone=PHONE)
    for contact in pair:
        edit(contact, staff, email="familia@example.invalid")
    assert listed(staff_client) == []


def test_the_same_answer_twice_changes_nothing(staff_client, staff, pair):
    first = decide(staff_client, "NOT_DUPLICATE").json()

    assert decide(staff_client, "NOT_DUPLICATE").json() == first
    entity_id = DuplicateCandidate.objects.get().id
    assert AuditEvent.objects.filter(entity_id=entity_id).count() == 1

    # A lost answer is asked for again later, about the contacts as that page showed them.
    edit(pair[0], staff, display_name="Ana Fictícia")
    repeated = decide(staff_client, "NOT_DUPLICATE", version=first["version"])
    assert (repeated.status_code, repeated.json()["version"]) == (200, first["version"] + 1)


def correct(contact, staff, what):
    if what == "name":
        edit(contact, staff, display_name="Eva Teste")
    elif what == "stage":
        move_card(card=contact.journey_card, to_stage="PENDENCIA", expected_version=1, actor=staff)
    else:
        laser = ClinicService.objects.create(code="laser", label="Laser")
        set_service_of_interest(
            card=contact.journey_card, service=laser, expected_version=1, actor=staff
        )


@pytest.mark.parametrize("decision", ["NOT_DUPLICATE", "MERGED"])
@pytest.mark.parametrize("side", ["contact_a", "contact_b"])
@pytest.mark.parametrize("what", ["name", "stage", "interest"])
def test_nobody_decides_over_a_colleagues_correction(
    staff_client, staff, pair, decision, side, what
):
    """They still share the phone, but the page shows one of them as they were before."""
    (row,) = listed(staff_client)
    correct(Contact.objects.get(id=row[side]["id"]), staff, what)

    response = decide(staff_client, decision, keep=str(pair[0].id), version=row["version"])

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"
    assert DuplicateCandidate.objects.get().state == "OPEN"
    assert not Contact.objects.filter(merged_into__isnull=False).exists()
    # After looking again, the same answer is accepted.
    assert decide(staff_client, decision, keep=str(pair[0].id)).status_code == 200


def test_a_different_answer_from_someone_else_conflicts(staff_client, pair):
    decide(staff_client, "NOT_DUPLICATE")

    response = decide(staff_client, "MERGED", keep=str(pair[0].id))

    assert response.status_code == 409
    assert Contact.objects.filter(merged_into__isnull=True).count() == 2


@pytest.mark.parametrize("decision", ["NOT_DUPLICATE", "MERGED"])
def test_a_pair_that_an_edit_set_apart_is_not_decided(staff_client, staff, pair, decision):
    edit(pair[1], staff, phone="+351910000011")

    response = decide(staff_client, decision, keep=str(pair[0].id))

    assert response.status_code == 409
    assert DuplicateCandidate.objects.get().state == "OPEN"
    assert not Contact.objects.filter(merged_into__isnull=False).exists()


@pytest.mark.parametrize("keep", ["nobody", "someone else"])
def test_a_merge_says_which_of_the_two_stays(staff_client, pair, contact, keep):
    body = {} if keep == "nobody" else {"keep": str(contact.id)}

    response = decide(staff_client, "MERGED", **body)

    assert response.status_code == 400
    assert "keep" in response.json()["error"]["details"]
    assert DuplicateCandidate.objects.get().state == "OPEN"


def test_unknown_answers_pairs_and_strangers_are_refused(client, staff, pair):
    assert client.get("/api/v1/duplicates").status_code == 401
    assert decide(client, "NOT_DUPLICATE").status_code == 401

    client.force_login(staff)
    assert decide(client, "OPEN").status_code == 400
    response = decide(client, "NOT_DUPLICATE", version=None)
    assert (response.status_code, list(response.json()["error"]["details"])) == (400, ["version"])
    unknown = client.post(
        f"/api/v1/duplicates/{uuid.uuid4()}/resolve",
        {"decision": "NOT_DUPLICATE", "version": 1},
        content_type="application/json",
    )
    assert unknown.status_code == 404


@pytest.mark.django_db(transaction=True)
def test_two_people_merging_opposite_ways_at_once_merge_once(staff):
    first, second = (
        create_contact(display_name=name, source="MANUAL", phone=PHONE) for name in ("Ana", "Eva")
    )
    candidate = the_pair()

    def keep(contact):
        return lambda: resolve_duplicate(
            candidate=candidate,
            decision="MERGED",
            keep=contact.id,
            expected_version=candidate.version,
            actor=staff,
        )

    outcomes = at_once(keep(first), keep(second))

    assert sorted(type(outcome).__name__ for outcome in outcomes) == [
        "ConflictError",
        "DuplicateCandidate",
    ]
    assert isinstance(next(o for o in outcomes if isinstance(o, Exception)), ConflictError)
    assert Contact.objects.filter(merged_into__isnull=False).count() == 1


@pytest.mark.django_db(transaction=True)
def test_a_merge_that_waited_for_the_other_answer_does_not_happen(staff):
    first, _ = (
        create_contact(display_name=name, source="MANUAL", phone=PHONE) for name in ("Ana", "Eva")
    )
    pair = the_pair()
    answer = {"candidate": pair, "expected_version": pair.version, "actor": staff}

    with transaction.atomic():
        resolve_duplicate(decision="NOT_DUPLICATE", **answer)
        thread, pid, outcome = in_thread(
            lambda: resolve_duplicate(decision="MERGED", keep=first.id, **answer)
        )
        assert is_blocked(pid)

    finish(thread)
    assert isinstance(outcome[0], ConflictError)
    assert not Contact.objects.filter(merged_into__isnull=False).exists()
