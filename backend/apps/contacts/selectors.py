"""Contact reads. Return querysets so views can paginate."""

from datetime import datetime, timedelta
from uuid import UUID

from django.db.models import QuerySet
from django.shortcuts import get_object_or_404

from .models import ConsentRecord, Contact, DuplicateCandidate


def search_contacts(*, query: str = "", include_archived: bool = False) -> QuerySet[Contact]:
    """Contacts screen: by name (trigram), or exact phone/email via blind index (RF-04)."""
    raise NotImplementedError("TEE-58")


def find_by_phone(*, phone: str) -> QuerySet[Contact]:
    """Contacts whose normalized phone matches, through the blind index."""
    raise NotImplementedError("TEE-29")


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


def get_duplicate(*, duplicate_id: UUID) -> DuplicateCandidate:
    return get_object_or_404(DuplicateCandidate, id=duplicate_id)
