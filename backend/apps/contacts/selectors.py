"""Contact reads. Return querysets so views can paginate."""

from datetime import datetime, timedelta
from uuid import UUID

from django.db.models import F, Max, OuterRef, Q, QuerySet, Subquery
from django.db.models.functions import Greatest
from django.shortcuts import get_object_or_404

from apps.accounts.models import User
from apps.core.crypto import blind_index
from apps.core.snapshot import snapshot

from .models import ConsentRecord, Contact, DuplicateCandidate, LeadSource
from .normalize import normalize_email, normalize_phone

# What happened with a contact, by its path from Contact.
ACTIVITY = (
    Max("last_activity_at"),  # when the contact was created; a website lead creates its own
    Max("channel_identities__conversation__last_message_at"),
    # Booked, moved, cancelled or attended here. Time passing and an export are nobody's action.
    Max(
        "appointments__history__occurred_at",
        filter=Q(
            appointments__history__event_type__in=(
                "CREATED",
                "RESCHEDULED",
                "CANCELLED",
                "ATTENDANCE_RECORDED",
            )
        ),
    ),
    # Moved or cancelled in Google while it was still ahead. A sync also writes a row when it
    # finds an event again that is over or was already cancelled.
    Max(
        "appointments__history__occurred_at",
        filter=Q(
            appointments__history__event_type="UPDATED_FROM_GOOGLE",
            appointments__history__state="CONFIRMED",
            appointments__history__occurred_at__lt=F("appointments__history__ends_at"),
        ),
    ),
    Max(
        "appointments__cancelled_at",
        filter=Q(appointments__cancelled_at__lt=F("appointments__ends_at")),
    ),
    Max("consents__recorded_at"),
    Max("journey_card__history__occurred_at"),
    Max("follow_ups__created_at"),
    Max("follow_ups__completed_at"),
    Max("notes__created_at"),
)


def last_activity(*, contact: str = "pk") -> Greatest:
    """When something last happened with a contact: a message in a linked conversation, a change
    to an appointment, a step on the board, a task opened or closed, a note or a consent decision.
    Derived when read, so every page and the retention rule agree. `contact` names the contact's
    id on the outer query."""
    row = Contact.objects.filter(pk=OuterRef(contact)).order_by().values("pk")
    return Greatest(*(Subquery(row.annotate(at=latest).values("at")) for latest in ACTIVITY))


def private_contact_fields(*, path: str) -> list[str]:
    """Columns to `.defer()` where only a contact's name is shown: personal data, and the citizen
    card, whose every reading is audited (RNF-09). `path` leads to the contact."""
    return [f"{path}__{field}" for field in ("phone", "email", "address", "citizen_card")]


def search_contacts(
    *, query: str = "", source: LeadSource | None = None, include_archived: bool = False
) -> QuerySet[Contact]:
    """Contacts screen: by name (trigram), or exact phone/email via blind index (RF-04)."""
    contacts = (
        Contact.objects.filter(anonymized_at__isnull=True, merged_into__isnull=True)
        .select_related("journey_card__service_of_interest")
        .annotate(last_activity=last_activity())
    )
    if source:
        contacts = contacts.filter(source=source)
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
    limit = now - WITHDRAWN_RETENTION
    return (
        Contact.objects.filter(
            anonymized_at__isnull=True, journey_card__stage="DESISTIU", last_activity_at__lt=limit
        )
        .annotate(last_activity=last_activity())
        .filter(last_activity__lt=limit)
    )


def shared_identifiers(*, first: Contact, second: Contact) -> list[str]:
    """What two contacts have in common, as reasons to think they are one person (RF-04)."""
    return [
        reason
        for reason, field in (("PHONE", "phone_index"), ("EMAIL", "email_index"))
        if getattr(first, field) and getattr(first, field) == getattr(second, field)
    ]


def open_duplicates() -> QuerySet[DuplicateCandidate]:
    raise NotImplementedError("TEE-58")


def get_contact(*, contact_id: UUID) -> Contact:
    """One contact or 404. Says whether a citizen card is stored without reading it (RNF-09)."""
    contacts = Contact.objects.select_related("campaign").annotate(
        last_activity=last_activity(), has_citizen_card=Q(citizen_card__isnull=False)
    )
    return get_object_or_404(contacts, id=contact_id)


def get_record(*, contact_id: UUID, user: User) -> dict:
    """What every page knows about one contact, all from the same moment, so that no part
    contradicts another."""
    from apps.journey.selectors import get_contact_card
    from apps.messaging.selectors import contact_conversations
    from apps.scheduling.selectors import contact_appointments

    with snapshot():
        contact = get_contact(contact_id=contact_id)
        return {
            "contact": contact,
            "card": get_contact_card(contact_id=contact.id),
            "conversations": list(contact_conversations(contact_id=contact.id)),
            "appointments": list(contact_appointments(contact_id=contact.id, user=user)),
        }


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
