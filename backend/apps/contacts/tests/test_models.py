from datetime import UTC, datetime

import pytest
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.db.models import ProtectedError

from apps.contacts.models import ANONYMIZED_NAME, ConsentRecord, Contact, DuplicateCandidate
from apps.contacts.normalize import normalize_email, normalize_phone
from apps.core.crypto import blind_index

pytestmark = pytest.mark.django_db
NOW = datetime(2026, 9, 24, 9, 0, tzinfo=UTC)  # R-TIME reference date


def make_contact(**fields):
    return Contact.objects.create(**{"display_name": "Ana Teste", "source": "MANUAL", **fields})


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("912 345 678", "+351912345678"),
        ("+351 912345678", "+351912345678"),
        ("00351912345678", "+351912345678"),
        ("12", None),
        ("", None),
    ],
)
def test_phone_normalization(raw, expected):
    assert normalize_phone(raw) == expected


def test_email_normalization():
    assert normalize_email("  Ana@Exemplo.PT ") == "ana@exemplo.pt"
    assert normalize_email("sem-arroba") is None


def test_phone_and_email_are_encrypted_and_found_by_blind_index():
    contact = make_contact(phone="912 345 678", email="Ana@Exemplo.pt", citizen_card="00000000")

    with connection.cursor() as cursor:
        cursor.execute("SELECT phone, email, citizen_card FROM contacts_contact")
        raw = b"".join(bytes(value) for value in cursor.fetchone())
    assert b"912345678" not in raw and b"exemplo" not in raw and b"00000000" not in raw

    same_phone_other_format = blind_index(normalize_phone("+351912345678"), purpose="phone")
    assert Contact.objects.get(phone_index=same_phone_other_format) == contact
    assert Contact.objects.get(id=contact.id).email == "ana@exemplo.pt"


def test_changing_phone_with_update_fields_keeps_the_index_in_sync():
    contact = make_contact(phone="912345678")
    contact.phone = "936000000"
    contact.save(update_fields=["phone"])

    contact.refresh_from_db()
    assert contact.phone_index == blind_index("+351936000000", purpose="phone")


def test_invalid_phone_is_refused_not_dropped():
    with pytest.raises(ValueError):
        make_contact(phone="12")


@pytest.mark.parametrize(
    "fields",
    [
        {"display_name": ANONYMIZED_NAME, "phone": "912345678"},
        {"display_name": "Ana Teste"},
    ],
)
def test_anonymized_contact_cannot_keep_personal_data(fields):
    with pytest.raises(IntegrityError):
        make_contact(anonymized_at=NOW, **fields)


def test_a_fully_anonymized_contact_is_accepted():
    contact = make_contact(display_name=ANONYMIZED_NAME, anonymized_at=NOW)

    assert contact.phone_index is None and contact.email_index is None


def test_contact_cannot_be_merged_into_itself_but_can_into_another():
    contact, kept = make_contact(), make_contact()
    contact.merged_into = kept
    contact.save()

    contact.merged_into = contact
    with pytest.raises(IntegrityError):
        contact.save()


def test_contacts_are_never_hard_deleted():
    with pytest.raises(ValueError, match="anonymize"):
        make_contact().delete()


def test_bulk_deleting_contacts_with_history_is_refused_too():
    contact = make_contact()
    ConsentRecord.objects.create(
        contact=contact,
        purpose="PRIVACY_TERMS",
        decision="GRANTED",
        policy_version="1.0",
        source="LANDING_PAGE",
    )

    with pytest.raises(ProtectedError):
        Contact.objects.filter(id=contact.id).delete()


def make_consent():
    return ConsentRecord.objects.create(
        contact=make_contact(),
        purpose="MARKETING",
        decision="DECLINED",
        policy_version="1.0",
        source="STAFF",
        ip_address="203.0.113.7",
        user_agent="Teste/1.0",
        recorded_at=NOW,
    )


def test_consent_records_are_append_only():
    consent = make_consent()

    assert ConsentRecord.objects.get(id=consent.id).ip_address == "203.0.113.7"
    with pytest.raises(ValueError):
        consent.save()
    with pytest.raises(ValueError):
        consent.delete()


@pytest.mark.parametrize("write", ["update", "delete"])
def test_consent_records_refuse_bulk_changes_in_the_database(write):
    rows = ConsentRecord.objects.filter(id=make_consent().id)

    with transaction.atomic(), pytest.raises(DatabaseError, match="append-only"):
        if write == "update":
            rows.update(decision="GRANTED")
        else:
            rows.delete()

    assert rows.get().decision == "DECLINED"


def test_anonymization_may_only_clear_the_consent_proof():
    rows = ConsentRecord.objects.filter(id=make_consent().id)

    with transaction.atomic(), pytest.raises(DatabaseError, match="append-only"):
        rows.update(ip_address=None, user_agent=None, decision="GRANTED")
    rows.update(ip_address=None, user_agent=None)

    cleared = rows.get()
    assert (cleared.ip_address, cleared.user_agent, cleared.decision) == (None, None, "DECLINED")


def test_duplicate_pairs_are_ordered_and_unique():
    first, second = sorted([make_contact(), make_contact()], key=lambda c: str(c.id))
    DuplicateCandidate.objects.create(contact_a=first, contact_b=second, reasons=["PHONE"])

    with transaction.atomic(), pytest.raises(IntegrityError):
        DuplicateCandidate.objects.create(contact_a=first, contact_b=second, reasons=["EMAIL"])
    with pytest.raises(IntegrityError):
        DuplicateCandidate.objects.create(contact_a=second, contact_b=first, reasons=["NAME"])


@pytest.mark.parametrize(
    ("state", "kept"), [("MERGED", None), ("MERGED", "another"), ("OPEN", "one of them")]
)
def test_only_a_merged_pair_names_the_one_that_stayed_and_always_does(state, kept):
    first, second = sorted([make_contact(), make_contact()], key=lambda c: str(c.id))
    who = {None: None, "another": make_contact(), "one of them": first}[kept]

    with pytest.raises(IntegrityError, match="duplicate_merged_keeps_one_of_the_pair"):
        DuplicateCandidate.objects.create(
            contact_a=first, contact_b=second, reasons=["PHONE"], state=state, kept=who
        )
