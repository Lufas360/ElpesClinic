"""Messaging attempt state persists without making unresolved work due again."""

import uuid
from datetime import timedelta

import pytest
from django.utils import timezone

from apps.messaging.models import ChannelAccount, ChannelIdentity, Conversation, Message
from apps.scheduling.models import Appointment, Calendar, NotificationJob
from apps.scheduling.selectors import due_notifications

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    "job_state,message_state", [("SENDING", "PENDING"), ("UNKNOWN", "UNKNOWN")]
)
def test_unresolved_notification_retains_source_without_becoming_due(
    staff, contact, job_state, message_state
):
    now = timezone.now()
    calendar = Calendar.objects.create(
        google_calendar_id="fictional-notification-calendar", label="Agenda fictícia"
    )
    appointment = Appointment.objects.create(
        calendar=calendar,
        contact=contact,
        created_by=staff,
        starts_at=now + timedelta(days=1),
        ends_at=now + timedelta(days=1, minutes=30),
        client_request_key=uuid.uuid4(),
    )
    account = ChannelAccount.objects.create(
        provider="WHATSAPP", external_account_id="fictional-notification-wa"
    )
    identity = ChannelIdentity.objects.create(
        channel_account=account,
        external_identity_id="fictional-recipient",
        contact=contact,
        link_state="LINKED",
    )
    conversation = Conversation.objects.create(channel_identity=identity)
    message = Message.objects.create(
        conversation=conversation,
        channel_account=account,
        direction="OUTBOUND",
        state=message_state,
        client_request_key=uuid.uuid4(),
        appointment=appointment,
    )
    pending = NotificationJob(
        appointment=appointment,
        appointment_version=appointment.version,
        kind="CONFIRMATION",
        state=job_state,
        due_at=now,
        channel_identity=identity,
        message=message,
        attempts=1,
        dispatched_at=now,
        error_code="dispatch_outcome_unknown" if job_state == "UNKNOWN" else "dispatch_in_progress",
    )
    pending.full_clean()
    pending.save()
    scheduled = NotificationJob.objects.create(
        appointment=appointment,
        appointment_version=appointment.version,
        kind="REMINDER_24H",
        due_at=now,
    )

    pending.refresh_from_db()
    message.refresh_from_db()
    assert (
        pending.state,
        pending.message_id,
        pending.channel_identity_id,
        pending.appointment_version,
        pending.attempts,
    ) == (
        job_state,
        message.id,
        identity.id,
        appointment.version,
        1,
    )
    assert message.state == message_state
    assert list(due_notifications(now=now).values_list("id", flat=True)) == [scheduled.id]
