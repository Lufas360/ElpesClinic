"""Existing follow-up contracts required by messaging; fictional records only."""

from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.http import Http404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.contacts.models import ANONYMIZED_NAME, Contact
from apps.core.errors import DomainError
from apps.core.models import AuditEvent
from apps.journey.models import FollowUp
from apps.journey.selectors import due_follow_ups
from apps.journey.services import create_follow_up

pytestmark = pytest.mark.django_db


def create(contact, staff, **overrides):
    values = {
        "contact_id": contact.id,
        "title": "Seguimento fictício",
        "due_at": timezone.now() + timedelta(days=1),
        "owner": staff,
        "waiting_on": "CLINIC",
        "actor": staff,
    }
    values.update(overrides)
    return create_follow_up(**values)


def test_creation_persists_owner_and_audit_without_changing_the_journey(contact, staff):
    card_version = contact.journey_card.version
    task = create(contact, staff, title="  Seguimento fictício  ")
    task.refresh_from_db()

    assert (task.title, task.state, task.version) == ("Seguimento fictício", "OPEN", 1)
    assert (task.contact_id, task.owner_id, task.created_by_id) == (contact.id, staff.id, staff.id)
    audit = AuditEvent.objects.get(entity_type="journey.followup", entity_id=task.id)
    assert (audit.actor_id, audit.action) == (staff.id, AuditEvent.Action.CREATE)
    assert task.title not in str(audit.changes)
    contact.journey_card.refresh_from_db()
    assert contact.journey_card.version == card_version


@pytest.mark.parametrize(
    "overrides",
    [
        {"title": " "},
        {"title": "x" * 201},
        {"waiting_on": "OTHER"},
        {"due_at": timezone.now().replace(tzinfo=None)},
    ],
)
def test_invalid_fields_never_create_a_task_or_audit(contact, staff, overrides):
    with pytest.raises(ValidationError):
        create(contact, staff, **overrides)
    assert not FollowUp.objects.exists()
    assert not AuditEvent.objects.filter(entity_type="journey.followup").exists()


def test_stale_inactive_owner_is_rejected(contact, staff):
    type(staff).objects.filter(pk=staff.pk).update(is_active=False)
    with pytest.raises(DomainError) as error:
        create(contact, staff)
    assert error.value.detail["code"] == "owner_unavailable"
    assert not FollowUp.objects.exists()


def test_missing_owner_is_rejected(contact, staff):
    with pytest.raises(DomainError):
        create(contact, staff, owner=None)
    assert not FollowUp.objects.exists()


def test_inactive_actor_cannot_create_for_an_active_owner(contact, staff):
    actor = type(staff).objects.create_user(username="inactive-fictional", is_active=False)
    with pytest.raises(PermissionDenied):
        create(contact, staff, actor=actor)
    assert not FollowUp.objects.exists()


@pytest.mark.parametrize("state", ["archived", "merged", "anonymized"])
def test_unavailable_contact_is_rejected(contact, staff, state):
    if state == "archived":
        contact.archived_at = timezone.now()
    elif state == "merged":
        contact.merged_into = Contact.objects.create(display_name="Outro fictício", source="MANUAL")
    else:
        contact.display_name = ANONYMIZED_NAME
        contact.anonymized_at = timezone.now()
        contact.phone = contact.citizen_card = None
    contact.save()
    with pytest.raises(DomainError):
        create(contact, staff)
    assert not FollowUp.objects.exists()


def test_unknown_contact_is_not_found(contact, staff):
    with pytest.raises(Http404):
        create(contact, staff, contact_id=uuid4())


def test_audit_failure_rolls_back_the_task(contact, staff):
    with (
        patch("apps.journey.services.record_audit", side_effect=RuntimeError("fictional failure")),
        pytest.raises(RuntimeError, match="fictional failure"),
    ):
        create(contact, staff)
    assert not FollowUp.objects.exists()


def test_list_returns_open_tasks_including_future_dates_with_owner_filter(contact, staff):
    later = create(contact, staff)
    earlier = create(contact, staff, due_at=timezone.now() - timedelta(hours=1))
    cancelled = create(contact, staff)
    cancelled.state = "CANCELLED"
    cancelled.save()

    assert list(due_follow_ups()) == [earlier, later]
    assert list(due_follow_ups(owner_id=staff.id)) == [earlier, later]
    assert not due_follow_ups(owner_id=uuid4()).exists()


def test_equal_deadlines_are_stable_and_done_tasks_are_excluded(contact, staff):
    first = create(contact, staff)
    second = create(contact, staff)
    done = create(contact, staff)
    done.state, done.completed_at = "DONE", timezone.now()
    done.save()
    assert list(due_follow_ups()) == sorted([first, second], key=lambda task: task.id)


@pytest.mark.parametrize("state", ["archived", "merged", "anonymized"])
def test_list_handles_subsequent_contact_changes(contact, staff, state):
    task = create(contact, staff)
    if state == "archived":
        contact.archived_at = timezone.now()
    elif state == "merged":
        contact.merged_into = Contact.objects.create(display_name="Outro fictício", source="MANUAL")
    else:
        contact.display_name = ANONYMIZED_NAME
        contact.anonymized_at = timezone.now()
        contact.phone = contact.citizen_card = None
    contact.save()
    assert list(due_follow_ups()) == ([task] if state == "archived" else [])


def test_staff_create_then_read_task_via_existing_api(staff_client, contact, staff):
    response = staff_client.post(
        "/api/v1/follow-ups",
        {
            "contact": str(contact.id),
            "title": "Seguimento fictício",
            "due_at": (timezone.now() + timedelta(days=1)).isoformat(),
            "owner": str(staff.id),
            "waiting_on": "CONTACT",
        },
        content_type="application/json",
    )
    assert response.status_code == 201
    task_id = response.json()["id"]
    page = staff_client.get("/api/v1/follow-ups", {"owner": str(staff.id), "page_size": 1})
    assert page.status_code == 200
    assert page.json()["count"] == 1
    assert page.json()["results"][0]["id"] == task_id


@pytest.mark.parametrize("case,expected", [("naive", 400), ("unknown_contact", 404)])
def test_api_refuses_ambiguous_time_and_unknown_contact(
    staff_client, contact, staff, case, expected
):
    response = staff_client.post(
        "/api/v1/follow-ups",
        {
            "contact": str(uuid4() if case == "unknown_contact" else contact.id),
            "title": "Seguimento fictício",
            "due_at": "2026-09-25T10:00:00" if case == "naive" else "2026-09-25T10:00:00Z",
            "owner": str(staff.id),
            "waiting_on": "CLINIC",
        },
        content_type="application/json",
    )
    assert response.status_code == expected
    assert not FollowUp.objects.exists()


@pytest.mark.parametrize("method", ["get", "post"])
def test_task_endpoints_require_sign_in(client, method):
    assert getattr(client, method)("/api/v1/follow-ups").status_code == 401


@pytest.mark.parametrize("field", ["contact", "owner"])
@pytest.mark.parametrize("value", ["not-a-uuid", {}, []])
def test_malformed_reference_is_400_not_500(staff_client, contact, staff, field, value):
    payload = {
        "contact": str(contact.id),
        "title": "Seguimento fictício",
        "due_at": "2026-09-25T10:00:00Z",
        "owner": str(staff.id),
        "waiting_on": "CLINIC",
    }
    payload[field] = value
    response = staff_client.post("/api/v1/follow-ups", payload, content_type="application/json")
    assert response.status_code == 400
    assert field in response.json()["error"]["details"]
    assert not FollowUp.objects.exists()
