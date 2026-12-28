"""Contact reads. Return querysets so views can paginate."""

from datetime import datetime, timedelta
from uuid import UUID

from django.db.models import Q, QuerySet
from django.shortcuts import get_object_or_404

from apps.core.crypto import blind_index

from .models import ConsentRecord, Contact, DuplicateCandidate
from .normalize import normalize_email, normalize_phone


def search_contacts(*, query: str = "", include_archived: bool = False) -> QuerySet[Contact]:
    """Contacts screen: by name (trigram), or exact phone/email via blind index (RF-04)."""
    contacts = Contact.objects.filter(
        anonymized_at__isnull=True, merged_into__isnull=True
    ).select_related("journey_card")
    if not include_archived:
        contacts = contacts.filter(archived_at__isnull=True)
    query = query.strip()
    if query:
        matches = Q(display_name__icontains=query)
        phone = normalize_phone(query)
        email = normalize_email(query)
        if phone:
            matches |= Q(phone_index=blind_index(phone, purpose="phone"))
        if email:
            matches |= Q(email_index=blind_index(email, purpose="email"))
        contacts = contacts.filter(matches)
    return contacts.order_by("display_name", "id")


def find_by_phone(*, phone: str) -> QuerySet[Contact]:
    """Contacts whose normalized phone matches, through the blind index."""
    normalized = normalize_phone(phone)
    if normalized is None:
        return Contact.objects.none()
    return Contact.objects.filter(phone_index=blind_index(normalized, purpose="phone"))


WITHDRAWN_RETENTION = timedelta(days=365)


def withdrawn_contacts_due_for_anonymization(*, now: datetime) -> QuerySet[Contact]:
    """Contacts in DESISTIU with no activity for 12 months, not yet anonymized (RGPD §3.1)."""
    return Contact.objects.filter(
        anonymized_at__isnull=True,
        journey_card__stage="DESISTIU",
        last_activity_at__lt=now - WITHDRAWN_RETENTION,
    )


def open_duplicates() -> QuerySet[DuplicateCandidate]:
    raise NotImplementedError("TEE-58")


def get_contact(*, contact_id: UUID) -> Contact:
    """One contact or 404."""
    return get_object_or_404(Contact.objects.select_related("campaign"), id=contact_id)


def contact_consents(*, contact_id: UUID) -> QuerySet[ConsentRecord]:
    return ConsentRecord.objects.filter(contact_id=contact_id).order_by("-recorded_at")


def has_opted_out(*, contact_id: UUID, purpose: ConsentRecord.Purpose) -> bool:
    """True when the contact's latest decision for the purpose is a refusal or withdrawal."""
    latest = contact_consents(contact_id=contact_id).filter(purpose=purpose).first()
    return latest is not None and latest.decision != ConsentRecord.Decision.GRANTED


def has_reminder_opt_out(*, contact_id: UUID) -> bool:
    """Treat tied latest refusals conservatively; their append order is unknown."""
    for purpose in (ConsentRecord.Purpose.MESSAGING, ConsentRecord.Purpose.REMINDERS):
        decisions = ConsentRecord.objects.filter(contact_id=contact_id, purpose=purpose)
        latest = decisions.order_by("-recorded_at").values_list("recorded_at", flat=True).first()
        if latest and decisions.filter(recorded_at=latest).exclude(decision="GRANTED").exists():
            return True
    return False


def get_duplicate(*, duplicate_id: UUID) -> DuplicateCandidate:
    return get_object_or_404(DuplicateCandidate, id=duplicate_id)
