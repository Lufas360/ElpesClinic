from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.utils import timezone

from apps.core.errors import DomainError
from apps.core.models import AuditEvent
from apps.journey.models import FollowUp
from apps.messaging.models import (
    ChannelAccount,
    ChannelIdentity,
    Conversation,
    Message,
    MessageFollowUp,
)
from apps.scheduling.models import Appointment, Calendar

pytestmark = pytest.mark.django_db


@pytest.fixture
def source(contact, staff):
    account = ChannelAccount.objects.create(provider="WHATSAPP", external_account_id="reply-source")
    identity = ChannelIdentity.objects.create(
        channel_account=account,
        external_identity_id="fictional-person",
        contact=contact,
        link_state="LINKED",
    )
    conversation = Conversation.objects.create(channel_identity=identity)
    message = Message.objects.create(
        conversation=conversation,
        channel_account=account,
        direction="INBOUND",
        state="RECEIVED",
        body="Pedido fictício de alteração",
    )
    appointment = Appointment.objects.create(
        calendar=Calendar.objects.create(google_calendar_id="reply-source", label="Fictício"),
        contact=contact,
        created_by=staff,
        starts_at=timezone.now(),
        ends_at=timezone.now() + timedelta(minutes=30),
        client_request_key=uuid4(),
    )
    return message, appointment


def payload(source, staff, **overrides):
    data = {
        "appointment": str(source[1].id),
        "reply": "CHANGE_REQUEST",
        "follow_up_owner": str(staff.id),
        "follow_up_due_at": "2026-09-25T10:00:00Z",
    }
    data.update(overrides)
    return data


def post(client, source, body):
    return client.post(
        f"/api/v1/messages/{source[0].id}/classify", body, content_type="application/json"
    )


@pytest.mark.parametrize("reply", ["CHANGE_REQUEST", "CANCEL_REQUEST"])
def test_request_creates_one_assigned_task_and_survives_history_reload(
    staff_client, staff, source, reply
):
    data = payload(source, staff, reply=reply)
    first = post(staff_client, source, data)
    assert first.status_code == 200
    task = FollowUp.objects.get()
    assert first.json()["follow_up"]["task"] == str(task.id)
    assert first.json()["follow_up"]["owner"] == str(staff.id)
    assert first.json()["follow_up"]["appointment"] == str(source[1].id)
    assert first.json()["follow_up"]["reason"] == reply
    assert post(staff_client, source, data).json()["follow_up"]["task"] == str(task.id)
    assert FollowUp.objects.count() == MessageFollowUp.objects.count() == 1
    history = staff_client.get(f"/api/v1/conversations/{source[0].conversation_id}/messages").json()
    assert history["results"][0]["follow_up"]["task"] == str(task.id)
    source[1].refresh_from_db()
    assert source[1].version == 1


@pytest.mark.parametrize(
    "field,value",
    [
        ("follow_up_owner", None),
        ("follow_up_due_at", None),
        ("follow_up_owner", "bad-uuid"),
        ("follow_up_due_at", "2026-09-25T10:00:00"),
    ],
)
def test_request_requires_explicit_owner_and_offset_deadline(
    staff_client, staff, source, field, value
):
    data = payload(source, staff)
    if value is None:
        data.pop(field)
    else:
        data[field] = value
    assert post(staff_client, source, data).status_code == 400
    source[0].refresh_from_db()
    assert source[0].appointment_reply is None
    assert not FollowUp.objects.exists()


def test_confirmation_creates_no_task_and_rejects_task_fields(staff_client, staff, source):
    body = {"appointment": str(source[1].id), "reply": "CONFIRMED"}
    response = post(staff_client, source, body)
    assert response.status_code == 200
    assert response.json()["follow_up"] is None
    assert not FollowUp.objects.exists()
    assert post(staff_client, source, payload(source, staff, reply="CONFIRMED")).status_code == 400


def test_task_failure_rolls_back_classification_and_audit(staff_client, staff, source):
    with patch(
        "apps.messaging.services.create_follow_up", side_effect=DomainError("fictional failure")
    ):
        response = post(staff_client, source, payload(source, staff))
    assert response.status_code == 400
    source[0].refresh_from_db()
    assert source[0].appointment_reply is None
    assert not FollowUp.objects.exists()
    assert not AuditEvent.objects.filter(entity_id=source[0].id).exists()


def test_changed_replay_returns_conflict_without_duplicate_tasks(staff_client, staff, source):
    assert post(staff_client, source, payload(source, staff)).status_code == 200
    changed = payload(source, staff, follow_up_due_at="2026-09-26T10:00:00Z")
    assert post(staff_client, source, changed).status_code == 409
    assert FollowUp.objects.count() == 1


def test_unknown_owner_fails_without_partial_classification(staff_client, staff, source):
    assert (
        post(staff_client, source, payload(source, staff, follow_up_owner=str(uuid4()))).status_code
        == 400
    )
    source[0].refresh_from_db()
    assert source[0].appointment_reply is None


def test_reading_absent_follow_up_does_not_create_it(staff_client, source):
    history = staff_client.get(f"/api/v1/conversations/{source[0].conversation_id}/messages").json()
    assert history["results"][0]["follow_up"] is None
    assert not FollowUp.objects.exists()


def test_conflicting_reclassification_rolls_back_its_message_audit(staff_client, staff, source):
    assert post(staff_client, source, payload(source, staff)).status_code == 200
    before = AuditEvent.objects.filter(entity_id=source[0].id).count()
    assert (
        post(staff_client, source, payload(source, staff, reply="CANCEL_REQUEST")).status_code
        == 409
    )
    source[0].refresh_from_db()
    assert source[0].appointment_reply == "CHANGE_REQUEST"
    assert AuditEvent.objects.filter(entity_id=source[0].id).count() == before
    assert FollowUp.objects.count() == 1


def test_confirmation_correction_keeps_existing_task_context_for_manual_review(
    staff_client, staff, source
):
    assert post(staff_client, source, payload(source, staff)).status_code == 200
    corrected = post(staff_client, source, {"appointment": str(source[1].id), "reply": "CONFIRMED"})
    assert corrected.status_code == 200
    assert corrected.json()["appointment_reply"] == "CONFIRMED"
    assert corrected.json()["follow_up"]["reason"] == "CHANGE_REQUEST"
    assert corrected.json()["follow_up"]["state"] == "OPEN"
