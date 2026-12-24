"""Notes and closing follow-up tasks (RF-07); fictional records only."""

import threading
from datetime import timedelta
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.db import connection, transaction
from django.db.models.signals import pre_save
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from django.utils.functional import SimpleLazyObject

from apps.contacts.models import ANONYMIZED_NAME, Contact, DuplicateCandidate
from apps.contacts.services import create_contact
from apps.core.errors import ConflictError
from apps.core.models import AuditEvent
from apps.core.tests.races import at_once, finish, in_thread, is_blocked
from apps.journey.models import FollowUp, Note
from apps.journey.services import add_note, complete_follow_up, create_follow_up

pytestmark = pytest.mark.django_db

TEXT = "Prefere ser contactada ao fim da tarde."


@pytest.fixture
def task(contact, staff):
    return create_follow_up(
        contact_id=contact.id,
        title="Ligar para confirmar interesse",
        due_at=timezone.now() - timedelta(hours=1),
        owner=staff,
        waiting_on="CLINIC",
        actor=staff,
    )


def add(client, contact, body):
    return client.post(
        f"/api/v1/contacts/{contact.id}/notes", {"body": body}, content_type="application/json"
    )


def close(client, task, version=1):
    return client.post(
        f"/api/v1/follow-ups/{task.id}/complete",
        {"version": version},
        content_type="application/json",
    )


def closing_audits(task):
    return AuditEvent.objects.filter(entity_id=task.id, action="UPDATE")


def test_a_note_is_stored_encrypted_and_never_copied_to_the_audit(staff_client, staff, contact):
    response = add(staff_client, contact, f"  {TEXT}  ")

    assert response.status_code == 201
    assert (response.json()["body"], response.json()["author_name"]) == (TEXT, "Equipa Receção")
    note = Note.objects.get(contact=contact)
    with connection.cursor() as cursor:
        cursor.execute("SELECT body FROM journey_note WHERE id = %s", [note.id])
        assert TEXT.encode() not in bytes(cursor.fetchone()[0])
    audit = AuditEvent.objects.get(entity_type="journey.note", entity_id=note.id)
    assert (audit.actor_id, audit.action, audit.changes) == (staff.id, "CREATE", {})


def test_a_note_and_its_audit_are_written_together_or_not_at_all(contact, staff):
    failing = patch("apps.journey.services.record_audit", side_effect=RuntimeError("fictional"))
    with failing, pytest.raises(RuntimeError):
        add_note(contact_id=contact.id, body=TEXT, author=staff)

    assert not Note.objects.exists()


def test_an_author_without_a_display_name_is_shown_by_username(client, contact):
    author = get_user_model().objects.create_user(username="sem-nome")
    client.force_login(author)

    assert add(client, contact, TEXT).json()["author_name"] == "sem-nome"


def test_the_newest_note_comes_first(staff_client, staff, contact):
    for body, days in [("Primeira", 2), ("Última", 0), ("Segunda", 1)]:
        note = add_note(contact_id=contact.id, body=body, author=staff)
        Note.objects.filter(id=note.id).update(created_at=timezone.now() - timedelta(days=days))

    page = staff_client.get(f"/api/v1/contacts/{contact.id}/notes").json()

    assert [note["body"] for note in page["results"]] == ["Última", "Segunda", "Primeira"]


@pytest.mark.parametrize("body", ["", "   ", "x" * 5001])
def test_blank_and_endless_notes_are_refused(staff_client, contact, body):
    response = add(staff_client, contact, body)

    assert response.status_code == 400
    assert "body" in response.json()["error"]["details"]
    assert not Note.objects.exists()


def take_off_the_list(contact, how):
    other = Contact.objects.create(display_name="Outra Fictícia", source="MANUAL")
    Contact.objects.filter(id=contact.id).update(
        **{
            "archived": {"archived_at": timezone.now()},
            "merged": {"merged_into": other},
            "anonymized": {
                "anonymized_at": timezone.now(),
                "display_name": ANONYMIZED_NAME,
                "phone": None,
                "phone_index": None,
                "citizen_card": None,
            },
        }[how]
    )


@pytest.mark.parametrize("how", ["archived", "merged", "anonymized"])
def test_no_notes_on_a_contact_that_left_the_list(staff_client, contact, how):
    take_off_the_list(contact, how)

    response = add(staff_client, contact, TEXT)

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "contact_unavailable"
    assert not Note.objects.exists()


@pytest.mark.parametrize("how", ["merged", "anonymized"])
def test_a_task_of_someone_merged_or_erased_is_not_closed_from_an_open_page(
    staff_client, contact, task, how
):
    take_off_the_list(contact, how)

    response = close(staff_client, task)

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "contact_unavailable"
    task.refresh_from_db()
    assert (task.state, task.version) == ("OPEN", 1)
    assert not closing_audits(task).exists()


def test_a_task_of_an_archived_contact_can_still_be_closed(staff_client, contact, task):
    take_off_the_list(contact, "archived")
    assert staff_client.get("/api/v1/follow-ups").json()["count"] == 1

    assert close(staff_client, task).json()["state"] == "DONE"


def test_closing_a_task_takes_it_off_the_open_list(staff_client, staff, contact, task):
    (shown,) = staff_client.get("/api/v1/follow-ups").json()["results"]
    assert (shown["contact_name"], shown["owner_name"]) == ("Ana Teste", "Equipa Receção")

    response = close(staff_client, task)

    assert response.status_code == 200
    body = response.json()
    assert (body["state"], body["version"]) == ("DONE", 2)
    assert body["completed_at"] == "2026-09-24T10:00:00+01:00"
    assert staff_client.get("/api/v1/follow-ups").json()["count"] == 0
    (audit,) = closing_audits(task)
    assert (audit.actor_id, audit.changes) == (staff.id, {"state": ["OPEN", "DONE"]})


def test_closing_the_same_task_again_changes_nothing(staff_client, task):
    first = close(staff_client, task).json()

    assert close(staff_client, task).json() == first
    assert closing_audits(task).count() == 1


def test_a_task_that_changed_meanwhile_is_not_closed(staff_client, task):
    FollowUp.objects.filter(id=task.id).update(version=2, title="Outra ação")

    assert close(staff_client, task).status_code == 409
    task.refresh_from_db()
    assert (task.state, task.completed_at) == ("OPEN", None)

    # Closed by someone who saw the change; this page still hasn't.
    assert close(staff_client, task, version=2).status_code == 200
    assert close(staff_client, task).status_code == 409


def test_a_cancelled_task_cannot_be_closed(staff_client, task):
    FollowUp.objects.filter(id=task.id).update(state="CANCELLED")

    response = close(staff_client, task)

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "follow_up_not_open"
    task.refresh_from_db()
    assert task.state == "CANCELLED"


def test_tasks_of_one_contact(staff_client, staff, task):
    other = Contact.objects.create(display_name="Outra Fictícia", source="MANUAL")
    create_follow_up(
        contact_id=other.id,
        title="Outra tarefa",
        due_at=timezone.now(),
        owner=staff,
        waiting_on="CONTACT",
        actor=staff,
    )

    page = staff_client.get("/api/v1/follow-ups", {"contact": task.contact_id}).json()

    assert [row["id"] for row in page["results"]] == [str(task.id)]
    assert staff_client.get("/api/v1/follow-ups", {"contact": "nope"}).status_code == 400


def test_notes_and_tasks_never_read_private_contact_data(staff_client, staff, contact, task):
    new_task = {
        "contact": str(contact.id),
        "title": "Ligar",
        "due_at": "2026-09-25T10:00:00+01:00",
        "owner": str(staff.id),
        "waiting_on": "CLINIC",
    }
    with CaptureQueriesContext(connection) as queries:
        responses = [
            staff_client.post("/api/v1/follow-ups", new_task, content_type="application/json"),
            add(staff_client, contact, TEXT),
            staff_client.get(f"/api/v1/contacts/{contact.id}/notes"),
            staff_client.get("/api/v1/follow-ups"),
            close(staff_client, task),
        ]

    assert [response.status_code for response in responses] == [201, 201, 200, 200, 200]
    sql = " ".join(query["sql"] for query in queries)
    for field in ("phone", "email", "address", "citizen_card"):
        assert f'"contacts_contact"."{field}"' not in sql


def test_notes_and_closing_need_sign_in(client, contact, task):
    assert add(client, contact, TEXT).status_code == 401
    assert client.get(f"/api/v1/contacts/{contact.id}/notes").status_code == 401
    assert close(client, task).status_code == 401


def test_an_unknown_contact_or_task_is_not_found(staff_client, contact, task):
    contact.id = task.id = "00000000-0000-4000-8000-000000000000"

    assert add(staff_client, contact, TEXT).status_code == 404
    assert staff_client.get(f"/api/v1/contacts/{contact.id}/notes").status_code == 404
    assert close(staff_client, task).status_code == 404


@pytest.mark.django_db(transaction=True)
def test_two_people_closing_one_task_at_once_close_it_once(staff, task):
    def close_it():
        return complete_follow_up(follow_up=task, expected_version=1, actor=staff)

    assert [closed.version for closed in at_once(close_it, close_it)] == [2, 2]
    assert closing_audits(task).count() == 1


@pytest.mark.django_db(transaction=True)
def test_retiring_someone_waits_for_the_task_that_chose_them(contact, staff):
    chosen = get_user_model().objects.create_user(username="de-saida")
    details = {"title": "Ligar", "due_at": timezone.now(), "waiting_on": "CLINIC"}

    with transaction.atomic():
        # A signed-in user is a lazy object around the real one.
        owner = SimpleLazyObject(lambda: chosen)
        task = create_follow_up(contact_id=contact.id, owner=owner, actor=staff, **details)
        thread, pid, outcome = in_thread(
            lambda: type(chosen).objects.filter(id=chosen.id).update(is_active=False)
        )
        assert is_blocked(pid)

    finish(thread)
    assert (outcome, task.owner) == ([1], chosen)


@pytest.mark.django_db(transaction=True)
def test_two_people_giving_each_other_a_task_at_once(contact, staff):
    """Each holds the other's staff row when it stores its own name as the task's author."""
    colleague = get_user_model().objects.create_user(username="colega")
    other = Contact.objects.create(display_name="Outra Fictícia", source="MANUAL")
    both_chose_an_owner = threading.Barrier(2)

    def wait_for_both(**_):
        both_chose_an_owner.wait(timeout=5)

    def give(contact, owner, actor):
        return lambda: create_follow_up(
            contact_id=contact.id,
            title="Ligar",
            due_at=timezone.now(),
            owner=owner,
            waiting_on="CLINIC",
            actor=actor,
        )

    pre_save.connect(wait_for_both, sender=FollowUp)
    try:
        outcomes = at_once(give(contact, colleague, staff), give(other, staff, colleague))
    finally:
        pre_save.disconnect(wait_for_both, sender=FollowUp)

    assert [task.owner_id for task in outcomes] == [colleague.id, staff.id]


@pytest.mark.django_db(transaction=True)
def test_a_task_being_created_does_not_hold_up_what_refers_to_the_contact(contact, staff):
    """It needs the contact to stay as it is. Someone new with the same phone, whom the possible
    duplicates then show next to this contact, doesn't have to wait for that."""
    with transaction.atomic():
        create_follow_up(
            contact_id=contact.id,
            title="Ligar",
            due_at=timezone.now(),
            owner=staff,
            waiting_on="CLINIC",
            actor=staff,
        )
        thread, _, outcome = in_thread(
            lambda: create_contact(display_name="Ana T.", source="MANUAL", phone=contact.phone)
        )
        finish(thread)

    assert outcome[0].display_name == "Ana T."
    pair = DuplicateCandidate.objects.get()
    assert {pair.contact_a, pair.contact_b} == {contact, outcome[0]}


@pytest.mark.parametrize("since", [{}, {"state": "DONE", "version": 2}], ids=["open", "closed"])
def test_a_task_moved_to_another_contact_meanwhile_conflicts(contact, staff, task, since):
    other = Contact.objects.create(display_name="Outra Fictícia", source="MANUAL")
    if since:
        since = {**since, "completed_at": timezone.now()}
    FollowUp.objects.filter(id=task.id).update(contact=other, **since)

    with pytest.raises(ConflictError):
        complete_follow_up(follow_up=task, expected_version=1, actor=staff)
