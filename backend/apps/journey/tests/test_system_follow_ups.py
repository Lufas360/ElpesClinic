"""System tasks retain honest authorship without weakening staff creation."""

from datetime import timedelta
from unittest.mock import patch

import pytest
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.contacts.models import ANONYMIZED_NAME, Contact
from apps.core.errors import DomainError
from apps.core.models import AuditEvent
from apps.journey import services
from apps.journey.models import FollowUp

pytestmark = pytest.mark.django_db


def system_task(contact, staff, **overrides):
    values = {
        "contact_id": contact.id,
        "title": "  Seguimento automático fictício  ",
        "due_at": timezone.now() + timedelta(hours=1),
        "owner": staff,
        "waiting_on": "CLINIC",
    }
    values.update(overrides)
    return services.create_system_follow_up(**values)


def test_system_task_and_audit_have_no_staff_author(contact, staff):
    version = contact.journey_card.version
    task = system_task(contact, staff)
    task.refresh_from_db()
    audit = AuditEvent.objects.get(entity_type="journey.followup", entity_id=task.id)
    assert task.created_by_id is None and audit.actor_id is None
    assert (task.owner_id, task.contact_id, task.state) == (staff.id, contact.id, "OPEN")
    assert task.title == "Seguimento automático fictício"
    assert task.due_at == timezone.now() + timedelta(hours=1)
    assert audit.action == "CREATE" and audit.changes == {}
    contact.journey_card.refresh_from_db()
    assert contact.journey_card.version == version


@pytest.mark.parametrize(
    "overrides",
    [
        {"title": " "},
        {"title": "x" * 201},
        {"waiting_on": "OTHER"},
        {"due_at": timezone.now().replace(tzinfo=None)},
    ],
)
def test_invalid_system_fields_are_atomic(contact, staff, overrides):
    with pytest.raises(ValidationError):
        system_task(contact, staff, **overrides)
    assert not FollowUp.objects.exists()
    assert not AuditEvent.objects.filter(entity_type="journey.followup").exists()


@pytest.mark.parametrize("owner_state", ["missing", "inactive"])
def test_system_task_requires_explicit_current_active_owner(contact, staff, owner_state):
    if owner_state == "inactive":
        type(staff).objects.filter(pk=staff.pk).update(is_active=False)
    with pytest.raises(DomainError) as error:
        system_task(contact, staff, owner=staff if owner_state == "inactive" else None)
    assert error.value.detail["code"] == "owner_unavailable"
    assert not FollowUp.objects.exists()


@pytest.mark.parametrize("state", ["archived", "merged", "anonymized"])
def test_system_task_rejects_unavailable_contact(contact, staff, state):
    if state == "archived":
        contact.archived_at = timezone.now()
    elif state == "merged":
        contact.merged_into = Contact.objects.create(display_name="Outro fictício", source="MANUAL")
    else:
        contact.display_name = ANONYMIZED_NAME
        contact.anonymized_at = timezone.now()
        contact.phone = contact.citizen_card = None
    contact.save()
    with pytest.raises(DomainError) as error:
        system_task(contact, staff)
    assert error.value.detail["code"] == "contact_unavailable"
    assert not FollowUp.objects.exists()


def test_system_audit_failure_rolls_back_creation(contact, staff):
    with (
        patch("apps.journey.services.record_audit", side_effect=RuntimeError("fictional failure")),
        pytest.raises(RuntimeError, match="fictional failure"),
    ):
        system_task(contact, staff)
    assert not FollowUp.objects.exists()


def test_staff_service_still_refuses_null_actor(contact, staff):
    with pytest.raises(PermissionDenied):
        services.create_follow_up(
            contact_id=contact.id,
            title="Tarefa fictícia",
            due_at=timezone.now(),
            owner=staff,
            waiting_on="CLINIC",
            actor=None,
        )
    assert not FollowUp.objects.exists()


def test_http_cannot_select_system_authorship(staff_client, contact, staff):
    response = staff_client.post(
        "/api/v1/follow-ups",
        {
            "contact": str(contact.id),
            "title": "Tarefa fictícia",
            "due_at": timezone.now().isoformat(),
            "owner": str(staff.id),
            "waiting_on": "CLINIC",
            "system": True,
            "created_by": None,
            "actor": None,
        },
        content_type="application/json",
    )
    assert response.status_code == 201
    task = FollowUp.objects.get(pk=response.json()["id"])
    audit = AuditEvent.objects.get(entity_type="journey.followup", entity_id=task.id)
    assert task.created_by_id == audit.actor_id == staff.id
