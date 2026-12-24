"""Contact reads. Return querysets so views can paginate."""

from datetime import datetime, timedelta
from uuid import UUID

from django.db.models import Case, F, Max, OuterRef, Q, QuerySet, Subquery, UUIDField, When
from django.db.models.functions import Coalesce, Greatest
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
    # Moved, cancelled or attended here. Time passing and an export are nobody's action.
    Max(
        "appointments__history__occurred_at",
        filter=Q(
            appointments__history__event_type__in=(
                "RESCHEDULED",
                "CANCELLED",
                "ATTENDANCE_RECORDED",
            )
        ),
    ),
    # Booked, imported, or moved or cancelled in Google, while it was still ahead. An import can
    # bring in an old event, and a sync also writes a row when it finds one again that is over or
    # was already cancelled.
    Max(
        "appointments__history__occurred_at",
        filter=(
            Q(appointments__history__event_type="CREATED")
            | Q(
                appointments__history__event_type="UPDATED_FROM_GOOGLE",
                appointments__history__state="CONFIRMED",
            )
        )
        & Q(appointments__history__occurred_at__lt=F("appointments__history__ends_at")),
    ),
    Max(
        "appointments__cancelled_at",
        filter=Q(appointments__cancelled_at__lt=F("appointments__ends_at")),
    ),
    Max("consents__recorded_at"),
    # Merging moves a card, not the person.
    Max(
        "journey_card__history__occurred_at",
        filter=~Q(journey_card__history__source="MERGE"),
    ),
    Max("follow_ups__created_at"),
    Max("follow_ups__completed_at"),
    Max("notes__created_at"),
    # The rest of a merged contact moves here; when it was created, its steps and its consents
    # stay where they were written.
    Max("merged_from__last_activity_at"),
    Max(
        "merged_from__journey_card__history__occurred_at",
        filter=~Q(merged_from__journey_card__history__source="MERGE"),
    ),
    Max("merged_from__consents__recorded_at"),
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


def _summaries() -> QuerySet[Contact]:
    """Contacts as lists show them."""
    return Contact.objects.select_related("journey_card__service_of_interest").annotate(
        last_activity=last_activity()
    )


def search_contacts(
    *,
    query: str = "",
    source: LeadSource | None = None,
    include_archived: bool = False,
    first: UUID | None = None,
) -> QuerySet[Contact]:
    """Contacts screen: by name (trigram), or exact phone/email via blind index (RF-04). If the
    contact in `first` is among those found, it leads them."""
    contacts = _summaries().filter(anonymized_at__isnull=True, merged_into__isnull=True)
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
    leads = [Case(When(pk=first, then=0), default=1)] if first else []
    return contacts.order_by(*leads, "display_name", "id")


def find_by_phone(*, phone: str) -> QuerySet[Contact]:
    """Contacts whose normalized phone matches, through the blind index."""
    normalized = normalize_phone(phone)
    if normalized is None:
        return Contact.objects.none()
    return Contact.objects.filter(
        phone_index=blind_index(normalized, purpose="phone"), merged_into__isnull=True
    )


WITHDRAWN_RETENTION = timedelta(days=365)


def withdrawn_contacts_due_for_anonymization(*, now: datetime) -> QuerySet[Contact]:
    """Contacts in DESISTIU with no activity for 12 months, not yet anonymized (RGPD §3.1). One
    that was merged is due with the one that stayed, which has what happened since."""
    limit = now - WITHDRAWN_RETENTION
    return (
        Contact.objects.filter(
            anonymized_at__isnull=True,
            merged_into__isnull=True,
            journey_card__stage="DESISTIU",
            last_activity_at__lt=limit,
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


def _duplicates() -> QuerySet[DuplicateCandidate]:
    """Pairs with both contacts as lists show them. One statement reads it all, so what a pair
    shares and the version shown with it belong together. That version adds those of both contacts
    and their cards: each only grows, so it is the same only if nothing changed."""
    sides = ("contact_a", "contact_b")
    return (
        DuplicateCandidate.objects.select_related(
            *(f"{side}__journey_card__service_of_interest" for side in sides)
        )
        .defer(*(f"{side}__citizen_card" for side in sides))
        .annotate(
            **{f"{side}_last_activity": last_activity(contact=side) for side in sides},
            version=F("contact_a__version")
            + F("contact_a__journey_card__version")
            + F("contact_b__version")
            + F("contact_b__journey_card__version"),
        )
    )


def open_duplicates() -> QuerySet[DuplicateCandidate]:
    """Pairs waiting for staff to decide (RF-04), newest first: both are still in the contact
    list and still share a phone or email, which a later edit can undo."""
    shared = Q(contact_a__phone_index=F("contact_b__phone_index")) | Q(
        contact_a__email_index=F("contact_b__email_index")
    )
    in_the_list = {
        f"{contact}__{gone}__isnull": True
        for contact in ("contact_a", "contact_b")
        for gone in ("archived_at", "anonymized_at", "merged_into")
    }
    return (
        _duplicates()
        .filter(shared, state=DuplicateCandidate.State.OPEN, **in_the_list)
        .order_by("-detected_at", "id")
    )


def get_contact(*, contact_id: UUID) -> Contact:
    """One contact or 404. Says whether a citizen card is stored without reading it (RNF-09)."""
    contacts = Contact.objects.select_related("campaign").annotate(
        last_activity=last_activity(), has_citizen_card=Q(citizen_card__isnull=False)
    )
    return get_object_or_404(contacts, id=contact_id)


def survivor(*, contact_id: UUID) -> Coalesce:
    """To filter by an id that a page or a link still has: after a merge, the contact that stayed
    (RF-04). The statement that reads the rows also finds whose they are now; between two
    statements, another merge could move them. An unknown id stays as it is."""
    merged_into = Contact.objects.filter(pk=contact_id).values("merged_into")
    return Coalesce(Subquery(merged_into), contact_id, output_field=UUIDField())


def surviving_id(*, contact_id: UUID) -> UUID:
    """The same as a value, for services. They hold a calendar or a Google connection, which keeps
    merges out, or look again once they hold the contact."""
    contact = Contact.objects.filter(pk=contact_id).values_list("merged_into", flat=True)
    return contact.first() or contact_id


def get_record_contact(*, contact_id: UUID) -> Contact:
    """The contact to show for a link: after a merge, the one that stayed."""
    return get_contact(contact_id=survivor(contact_id=contact_id))


def get_record(*, contact_id: UUID, user: User) -> dict:
    """What every page knows about the contact to show for a link, all from the same moment, so
    that no part contradicts another."""
    from apps.journey.selectors import get_contact_card
    from apps.messaging.selectors import contact_conversations
    from apps.scheduling.selectors import contact_appointments

    with snapshot():
        contact = get_record_contact(contact_id=contact_id)
        return {
            "contact": contact,
            "card": get_contact_card(contact_id=contact.id),
            "conversations": list(contact_conversations(contact_id=contact.id)),
            "appointments": list(contact_appointments(contact_id=contact.id, user=user)),
        }


def contact_consents(*, contact_id: UUID) -> QuerySet[ConsentRecord]:
    """Every decision of a contact and of those merged into it, newest first. The records are
    proof and never change (RF-26), so a merge leaves them where they are."""
    stayed = survivor(contact_id=contact_id)
    return ConsentRecord.objects.filter(
        Q(contact_id=stayed) | Q(contact__merged_into=stayed)
    ).order_by("-recorded_at")


def has_opted_out(*, contact_id: UUID, purpose: ConsentRecord.Purpose) -> bool:
    """True when the contact's latest decision for the purpose is a refusal or withdrawal."""
    latest = contact_consents(contact_id=contact_id).filter(purpose=purpose).first()
    return latest is not None and latest.decision != ConsentRecord.Decision.GRANTED


def has_reminder_opt_out(*, contact_id: UUID) -> bool:
    """Treat tied latest refusals conservatively; their append order is unknown."""
    for purpose in (ConsentRecord.Purpose.MESSAGING, ConsentRecord.Purpose.REMINDERS):
        decisions = contact_consents(contact_id=contact_id).filter(purpose=purpose)
        latest = decisions.values_list("recorded_at", flat=True).first()
        if latest and decisions.filter(recorded_at=latest).exclude(decision="GRANTED").exists():
            return True
    return False


def get_duplicate(*, duplicate_id: UUID) -> DuplicateCandidate:
    return get_object_or_404(_duplicates(), id=duplicate_id)
