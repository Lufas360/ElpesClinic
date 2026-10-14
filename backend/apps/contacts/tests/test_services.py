import pytest

from apps.contacts import services
from apps.contacts.models import ConsentRecord, Contact, DuplicateCandidate
from apps.contacts.selectors import find_by_phone

pytestmark = pytest.mark.django_db


def test_find_by_phone_matches_any_format_and_ignores_invalid_input():
    contact = Contact.objects.create(
        display_name="Ana Teste", source="MANUAL", phone="+351910000007"
    )

    assert list(find_by_phone(phone="910 000 007")) == [contact]
    assert list(find_by_phone(phone="00351910000007")) == [contact]
    assert list(find_by_phone(phone="12")) == []


def test_consent_and_its_audit_are_written_together_or_not_at_all(monkeypatch):
    contact = Contact.objects.create(display_name="Ana Teste", source="MANUAL")

    def broken_audit(**kwargs):
        raise RuntimeError("audit store down")

    monkeypatch.setattr(services, "record_audit", broken_audit)
    with pytest.raises(RuntimeError):
        services.record_consent(
            contact=contact,
            purpose="MARKETING",
            decision="GRANTED",
            policy_version="1.0",
            source="STAFF",
        )

    assert not ConsentRecord.objects.exists()


def test_duplicate_flags_are_written_together_or_not_at_all(monkeypatch):
    existing = [
        Contact.objects.create(display_name=f"Ana {i}", source="MANUAL", phone="+351910000008")
        for i in range(2)
    ]
    newcomer = Contact.objects.create(display_name="Ana", source="MANUAL", phone="+351910000008")
    original_create = DuplicateCandidate.objects.get_or_create
    calls = []

    def fail_on_second(**kwargs):
        calls.append(kwargs)
        if len(calls) == 2:
            raise RuntimeError("database hiccup")
        return original_create(**kwargs)

    monkeypatch.setattr(DuplicateCandidate.objects, "get_or_create", fail_on_second)
    with pytest.raises(RuntimeError):
        services.detect_duplicates(contact=newcomer)

    assert len(existing) == 2
    assert not DuplicateCandidate.objects.exists()
