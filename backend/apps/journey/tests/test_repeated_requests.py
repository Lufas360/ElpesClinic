"""A note or a task is written once, however often the page has to ask (RNF-03); fictional data."""

import uuid

import pytest
from django.utils import timezone

from apps.contacts.models import DuplicateCandidate
from apps.contacts.selectors import get_duplicate
from apps.contacts.services import create_contact, resolve_duplicate
from apps.core.models import AuditEvent
from apps.core.tests.races import at_once
from apps.journey.models import FollowUp, Note
from apps.journey.services import add_note, complete_follow_up, create_follow_up

pytestmark = pytest.mark.django_db


@pytest.fixture
def send(staff_client, staff, contact):
    def note(note_id, contact=contact, **changes):
        body = {"id": str(note_id), "body": "Prefere a tarde.", **changes}
        url = f"/api/v1/contacts/{contact.id}/notes"
        return staff_client.post(url, body, content_type="application/json")

    def task(task_id, contact=contact, **changes):
        body = {
            "id": str(task_id),
            "contact": str(contact.id),
            "title": "Ligar",
            "due_at": "2026-09-25T10:00:00+01:00",
            "owner": str(staff.id),
            "waiting_on": "CLINIC",
            **changes,
        }
        return staff_client.post("/api/v1/follow-ups", body, content_type="application/json")

    return {"note": note, "task": task}


@pytest.mark.parametrize(("what", "model"), [("note", Note), ("task", FollowUp)])
def test_repeating_a_request_whose_answer_was_lost_writes_it_once(send, what, model):
    chosen = uuid.uuid4()
    first = send[what](chosen)

    again = send[what](chosen)

    assert (first.status_code, first.json()["id"]) == (201, str(chosen))
    assert (again.status_code, again.json()) == (201, first.json())
    assert model.objects.count() == 1
    assert AuditEvent.objects.filter(action="CREATE").count() == 1


@pytest.mark.parametrize("what", ["note", "task"])
def test_a_colleague_who_signed_in_since_can_confirm_it(send, staff_client, admin, what):
    chosen = uuid.uuid4()
    first = send[what](chosen)
    staff_client.force_login(admin)

    again = send[what](chosen)

    assert (again.status_code, again.json()) == (201, first.json())
    assert Note.objects.count() + FollowUp.objects.count() == 1


@pytest.mark.parametrize(
    ("what", "changes"),
    [
        ("note", {"body": "Prefere a manhã."}),
        ("task", {"title": "Escrever"}),
        ("task", {"due_at": "2026-09-26T10:00:00+01:00"}),
        ("task", {"waiting_on": "CONTACT"}),
    ],
)
def test_the_same_id_for_something_else_conflicts(send, what, changes):
    chosen = uuid.uuid4()
    send[what](chosen)

    assert send[what](chosen, **changes).status_code == 409
    assert Note.objects.count() + FollowUp.objects.count() == 1


@pytest.mark.parametrize("what", ["note", "task"])
def test_the_same_id_for_someone_else_conflicts(send, what):
    chosen = uuid.uuid4()
    send[what](chosen)
    other = create_contact(display_name="Rui Fictício", source="MANUAL")

    assert send[what](chosen, contact=other).status_code == 409


def test_a_repeated_task_that_was_closed_meanwhile_stays_closed(send, staff):
    chosen = uuid.uuid4()
    send["task"](chosen)
    complete_follow_up(follow_up=FollowUp.objects.get(), expected_version=1, actor=staff)

    again = send["task"](chosen)

    assert (again.status_code, again.json()["state"]) == (201, "DONE")


@pytest.mark.parametrize(("what", "model"), [("note", Note), ("task", FollowUp)])
def test_a_repeated_request_is_confirmed_after_a_merge(send, staff, contact, what, model):
    stays = create_contact(display_name="Ana Fictícia", source="MANUAL", phone=contact.phone)
    chosen = uuid.uuid4()
    send[what](chosen)
    pair = get_duplicate(duplicate_id=DuplicateCandidate.objects.get().id)
    resolve_duplicate(
        candidate=pair,
        decision="MERGED",
        keep=stays.id,
        expected_version=pair.version,
        actor=staff,
    )

    again, other = send[what](chosen), send[what](uuid.uuid4())

    assert (again.status_code, again.json()["id"]) == (201, str(chosen))
    assert (other.status_code, other.json()["error"]["code"]) == (400, "contact_unavailable")
    assert model.objects.get().contact_id == stays.id


@pytest.mark.django_db(transaction=True)
def test_the_same_request_twice_at_once_writes_it_once(staff, contact):
    chosen, due_at = uuid.uuid4(), timezone.now()

    def note():
        return add_note(note_id=chosen, contact_id=contact.id, body="Ligar à tarde.", author=staff)

    def task():
        return create_follow_up(
            follow_up_id=chosen,
            contact_id=contact.id,
            title="Ligar",
            due_at=due_at,
            owner=staff,
            waiting_on="CLINIC",
            actor=staff,
        )

    for work in (note, task):
        assert [written.id for written in at_once(work, work)] == [chosen, chosen]
    assert (Note.objects.count(), FollowUp.objects.count()) == (1, 1)
