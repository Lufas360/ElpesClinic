from datetime import UTC, datetime, timedelta

import pytest

from apps.contacts import services
from apps.contacts.models import Contact
from apps.contacts.selectors import withdrawn_contacts_due_for_anonymization
from apps.contacts.tasks import anonymize_withdrawn_contacts
from apps.journey.models import JourneyCard

pytestmark = pytest.mark.django_db
NOW = datetime(2026, 9, 24, 9, 0, tzinfo=UTC)  # R-TIME reference date


def contact(name, stage, inactive_for, anonymized=False):
    row = Contact.objects.create(
        display_name="Contacto anonimizado" if anonymized else name,
        source="MANUAL",
        last_activity_at=NOW - inactive_for,
        anonymized_at=NOW if anonymized else None,
    )
    JourneyCard.objects.create(contact=row, stage=stage)
    return row


def test_only_withdrawn_contacts_inactive_for_12_months_are_due():
    due = contact("Due", "DESISTIU", timedelta(days=366))
    contact("Recent", "DESISTIU", timedelta(days=364))
    contact("Active stage", "ACOMPANHAMENTO", timedelta(days=500))
    contact("Done already", "DESISTIU", timedelta(days=500), anonymized=True)

    assert list(withdrawn_contacts_due_for_anonymization(now=NOW)) == [due]


def test_the_service_anonymizes_each_due_contact(monkeypatch):
    due = contact("Due", "DESISTIU", timedelta(days=400))
    anonymized = []
    monkeypatch.setattr(
        services, "anonymize_contact", lambda *, contact, actor: anonymized.append(contact)
    )

    assert services.anonymize_withdrawn_contacts(now=NOW) == 1
    assert anonymized == [due]


def test_the_task_only_delegates(monkeypatch):
    calls = []
    monkeypatch.setattr(
        services, "anonymize_withdrawn_contacts", lambda *, now: calls.append(now) or 0
    )

    anonymize_withdrawn_contacts.call()

    assert len(calls) == 1
