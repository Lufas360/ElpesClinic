from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.contacts.api.serializers import ConsentSerializer
from apps.contacts.models import ConsentRecord
from apps.messaging.services import check_reminder_consent

pytestmark = pytest.mark.django_db


def record(contact, purpose, decision, offset=0):
    return ConsentRecord.objects.create(
        contact=contact,
        purpose=purpose,
        decision=decision,
        policy_version="fictional-v1",
        source="STAFF",
        recorded_at=timezone.now() + timedelta(seconds=offset),
    )


def test_reminder_refusal_does_not_change_general_messaging_consent(contact):
    record(contact, "REMINDERS", "WITHDRAWN")
    assert check_reminder_consent(contact_id=contact.id) is False
    from apps.contacts.selectors import has_opted_out

    assert not has_opted_out(contact_id=contact.id, purpose=ConsentRecord.Purpose.MESSAGING)


def test_latest_reminder_decision_is_used(contact):
    record(contact, "REMINDERS", "DECLINED")
    record(contact, "REMINDERS", "GRANTED", offset=1)
    assert check_reminder_consent(contact_id=contact.id) is True


def test_general_messaging_refusal_blocks_reminders(contact):
    record(contact, "MESSAGING", "WITHDRAWN")
    record(contact, "REMINDERS", "GRANTED")
    assert check_reminder_consent(contact_id=contact.id) is False


def test_unknown_contact_is_rejected():
    import uuid

    with pytest.raises(ValidationError):
        check_reminder_consent(contact_id=uuid.uuid4())


def test_reminder_consent_purpose_is_accepted_by_existing_serializer():
    serializer = ConsentSerializer()
    assert "REMINDERS" in serializer.fields["purpose"].choices


@pytest.mark.parametrize("purpose", ["MESSAGING", "REMINDERS"])
@pytest.mark.parametrize(
    "first,last,allowed", [("GRANTED", "WITHDRAWN", False), ("WITHDRAWN", "GRANTED", True)]
)
def test_latest_decision_in_both_directions(contact, purpose, first, last, allowed):
    record(contact, purpose, first)
    record(contact, purpose, last, offset=1)
    assert check_reminder_consent(contact_id=contact.id) is allowed


def test_staff_service_records_and_audits_reminder_refusal(contact, staff):
    from apps.contacts.services import record_consent
    from apps.core.models import AuditEvent

    consent = record_consent(
        contact=contact,
        purpose="REMINDERS",
        decision="WITHDRAWN",
        policy_version="fictional-v1",
        source="STAFF",
        actor=staff,
    )
    assert consent.recorded_by == staff
    assert AuditEvent.objects.filter(entity_id=consent.id, actor=staff, action="CONSENT").exists()
    assert check_reminder_consent(contact_id=contact.id) is False


@pytest.mark.parametrize("purpose", ["MESSAGING", "REMINDERS"])
def test_equal_timestamp_refusal_takes_precedence(contact, purpose):
    record(contact, purpose, "GRANTED")
    record(contact, purpose, "WITHDRAWN")
    assert check_reminder_consent(contact_id=contact.id) is False
