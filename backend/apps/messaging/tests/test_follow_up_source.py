from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.db import connections
from django.http import Http404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.accounts.models import GoogleCalendarConnection
from apps.contacts.models import Contact
from apps.core.errors import ConflictError, DomainError
from apps.core.models import AuditEvent
from apps.journey.models import FollowUp
from apps.messaging import models, services
from apps.scheduling.models import Appointment, Calendar

pytestmark = pytest.mark.django_db


@pytest.fixture
def source(contact, staff):
    account = models.ChannelAccount.objects.create(
        provider="WHATSAPP", external_account_id="source"
    )
    identity = models.ChannelIdentity.objects.create(
        channel_account=account,
        external_identity_id="fictional-person",
        contact=contact,
        link_state="LINKED",
    )
    conversation = models.Conversation.objects.create(channel_identity=identity)
    appointment = Appointment.objects.create(
        calendar=Calendar.objects.create(google_calendar_id="fictional-source", label="Fictício"),
        contact=contact,
        created_by=staff,
        starts_at=timezone.now(),
        ends_at=timezone.now() + timedelta(minutes=30),
        client_request_key=uuid4(),
    )
    return models.Message.objects.create(
        conversation=conversation,
        channel_account=account,
        direction="INBOUND",
        state="RECEIVED",
        body="Pedido fictício confidencial",
        appointment=appointment,
        appointment_reply="CHANGE_REQUEST",
    )


def create(source, staff, **overrides):
    args = dict(
        message=source, owner=staff, due_at=timezone.now() + timedelta(hours=1), actor=staff
    )
    args.update(overrides)
    return services.create_message_follow_up(**args)


def test_replay_preserves_one_task_source_and_audit(source, staff):
    before = (source.appointment.state, source.appointment.version)
    task = create(source, staff)
    assert create(source, staff).id == task.id
    assert FollowUp.objects.count() == 1
    link = models.MessageFollowUp.objects.get(message=source)
    assert (link.task_id, link.appointment_id, link.reason) == (
        task.id,
        source.appointment_id,
        "CHANGE_REQUEST",
    )
    assert task.contact_id == source.appointment.contact_id
    assert source.body not in task.title
    assert AuditEvent.objects.filter(entity_type="journey.followup").count() == 1
    source.appointment.refresh_from_db()
    assert (source.appointment.state, source.appointment.version) == before


def test_confirmed_outbound_failure_can_create_follow_up(source, staff):
    source.direction, source.state, source.appointment_reply = "OUTBOUND", "FAILED", None
    source.client_request_key = uuid4()
    source.save()
    task = create(source, staff)
    assert task.state == "OPEN"
    assert models.MessageFollowUp.objects.get(message=source).reason == "DELIVERY_FAILURE"


@pytest.mark.parametrize("state", ["PENDING", "UNKNOWN", "SENT", "DELIVERED", "READ"])
def test_uncertain_or_successful_outbound_is_not_a_confirmed_failure(source, staff, state):
    source.direction, source.state, source.appointment_reply = "OUTBOUND", state, None
    source.client_request_key = uuid4()
    source.save()
    with pytest.raises(DomainError):
        create(source, staff)
    assert not FollowUp.objects.exists()


def test_confirmation_is_not_a_change_task(source, staff):
    source.appointment_reply = "CONFIRMED"
    source.save()
    with pytest.raises(DomainError):
        create(source, staff)
    assert not FollowUp.objects.exists()


@pytest.mark.parametrize("outbound", [False, True])
def test_changed_source_state_conflicts_with_historical_intent(source, staff, outbound):
    if outbound:
        source.direction, source.state, source.appointment_reply = "OUTBOUND", "FAILED", None
        source.client_request_key = uuid4()
        source.save()
    create(source, staff)
    if outbound:
        source.state = "DELIVERED"
    else:
        source.appointment_reply = "CONFIRMED"
    source.save()
    with pytest.raises(ConflictError):
        create(source, staff)
    assert FollowUp.objects.count() == 1


@pytest.mark.parametrize("field", ["deadline", "owner", "reason"])
def test_replay_with_different_intent_conflicts(source, staff, field):
    create(source, staff)
    overrides = {}
    if field == "deadline":
        overrides["due_at"] = timezone.now() + timedelta(days=1)
    elif field == "owner":
        overrides["owner"] = type(staff).objects.create_user(username="other-fictional")
    else:
        source.appointment_reply = "CANCEL_REQUEST"
        source.save()
    with pytest.raises(ConflictError):
        create(source, staff, **overrides)
    assert FollowUp.objects.count() == 1


def test_invalid_contact_link_is_refused(source, staff):
    identity = source.conversation.channel_identity
    identity.link_state, identity.contact = "UNLINKED", None
    identity.save()
    with pytest.raises(DomainError):
        create(source, staff)
    assert not FollowUp.objects.exists()


def test_inactive_actor_and_owner_cannot_create(source, staff):
    inactive = type(staff).objects.create_user(username="inactive-fictional", is_active=False)
    with pytest.raises(PermissionDenied):
        create(source, staff, actor=inactive)
    with pytest.raises(DomainError):
        create(source, staff, owner=inactive)
    assert not FollowUp.objects.exists()


def test_private_appointment_access_is_rechecked_on_replay(source, staff):
    create(source, staff)
    other = type(staff).objects.create_user(username="private-fictional")
    connection = GoogleCalendarConnection.objects.create(
        user=other,
        google_subject="fictional-subject",
        account_email="fictional@example.invalid",
        refresh_token="fictional-grant",
        scopes="fictional",
    )
    Appointment.objects.filter(pk=source.appointment_id).update(
        calendar=None,
        personal_connection=connection,
        google_subject_at_booking="fictional-subject",
        personal_google_calendar_id="fictional",
    )
    with pytest.raises(Http404):
        create(source, staff)
    assert FollowUp.objects.count() == 1


def test_contact_mismatch_cannot_create_a_task(source, staff):
    identity = source.conversation.channel_identity
    identity.contact = Contact.objects.create(display_name="Outro fictício", source="MANUAL")
    identity.save()
    with pytest.raises(DomainError):
        create(source, staff)
    assert not FollowUp.objects.exists()


def test_archived_contact_is_rejected_even_on_replay(source, staff):
    create(source, staff)
    Contact.objects.filter(pk=source.appointment.contact_id).update(archived_at=timezone.now())
    with pytest.raises(DomainError):
        create(source, staff)
    assert FollowUp.objects.count() == 1


def test_naive_deadline_cannot_create_a_task(source, staff):
    with pytest.raises(ValidationError):
        create(source, staff, due_at=timezone.now().replace(tzinfo=None))
    assert not FollowUp.objects.exists()


def test_replay_does_not_reopen_a_completed_task(source, staff):
    task = create(source, staff)
    FollowUp.objects.filter(pk=task.pk).update(state="DONE", completed_at=timezone.now())
    assert create(source, staff).state == "DONE"
    assert FollowUp.objects.count() == 1


def test_link_audit_failure_rolls_back_the_task_and_its_audit(source, staff):
    with (
        patch(
            "apps.messaging.services.record_audit", side_effect=RuntimeError("fictional failure")
        ),
        pytest.raises(RuntimeError, match="fictional failure"),
    ):
        create(source, staff)
    assert not FollowUp.objects.exists()
    assert not models.MessageFollowUp.objects.exists()
    assert not AuditEvent.objects.filter(entity_type="journey.followup").exists()


@pytest.mark.django_db(transaction=True)
def test_five_workers_create_one_task(source, staff):
    barrier = Barrier(5)
    due = timezone.now() + timedelta(hours=1)

    def worker():
        try:
            barrier.wait(timeout=10)
            return create(source, staff, due_at=due).id
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(lambda _: worker(), range(5)))
    assert len(set(results)) == 1
    assert FollowUp.objects.count() == models.MessageFollowUp.objects.count() == 1
