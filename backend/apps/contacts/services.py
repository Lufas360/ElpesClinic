"""Contact writes (RF-01–RF-04, RF-26, RNF-09). Writes that touch several rows are atomic.

Unbuilt functions raise NotImplementedError (the API answers 501) and name their Linear issue.
"""

import json
import uuid
from datetime import datetime

from django.db import connection, transaction
from django.db.models import F, Q
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.accounts.models import GoogleCalendarConnection, User
from apps.core.crypto import REDACTED, blind_index
from apps.core.errors import ConflictError, DomainError
from apps.core.models import AuditEvent
from apps.core.services import record_audit
from apps.journey.models import ClinicService, JourneyCard, StageHistory
from apps.scheduling.models import Appointment, Calendar

from . import selectors
from .merging import ContactMerged, follow_merge
from .models import ConsentRecord, Contact, DuplicateCandidate, LeadSource


def _lock_identifiers(identifiers: list[str]) -> None:
    """Serialize creators of contacts sharing a phone or email until commit, so duplicate
    detection always sees the other row (RF-04)."""
    with connection.cursor() as cursor:
        for value in sorted(identifiers):
            cursor.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", [value])


def _digest(*request) -> str:
    """Tells a repeated request from another one. Keyed, because the audit it stays in outlives an
    erased contact (RF-22) and may not give its details away."""
    values = json.dumps([None if value is None else str(value) for value in request])
    return blind_index(values, purpose="contact_request")


@transaction.atomic
def create_contact(
    *,
    display_name: str,
    source: LeadSource,
    phone: str | None = None,
    email: str | None = None,
    campaign_id: uuid.UUID | None = None,
    first_request_id: uuid.UUID | None = None,
    service_of_interest: ClinicService | None = None,
    stage_source: StageHistory.Source = StageHistory.Source.MANUAL,
    actor: User | None = None,
    contact_id: uuid.UUID | None = None,
) -> Contact:
    """Create a contact and its journey card together (RF-02, RF-05), audit it, and flag
    possible duplicates (RF-04). Phone and email must already be valid. An interest that was
    retired meanwhile is refused to staff; without an `actor`, the contact is created without it.
    With a `contact_id` the caller chose, the same request again returns the contact it already
    created, as it is now (RNF-03)."""
    _lock_identifiers(
        [
            *([str(contact_id)] if contact_id else []),
            *(
                blind_index(value, purpose=purpose)
                for value, purpose in ((phone, "phone"), (email, "email"))
                if value
            ),
        ]
    )
    interest = service_of_interest and service_of_interest.pk
    asked = {"request": [None, _digest(display_name, source, phone, email, interest)]}
    if contact_id and Contact.objects.filter(pk=contact_id).exists():
        first = AuditEvent.objects.filter(
            action=AuditEvent.Action.CREATE,
            entity_type=Contact._meta.label_lower,
            entity_id=contact_id,
            changes=asked,
        )
        if not first.exists():
            raise ConflictError()
        return selectors.get_record_contact(contact_id=contact_id)
    active = ClinicService.objects.select_for_update(no_key=True).filter(is_active=True)
    if service_of_interest and not active.filter(pk=service_of_interest.pk).exists():
        if actor:
            says = "Este interesse já não está disponível."
            raise ValidationError({"service_of_interest": [says]})
        service_of_interest = None
    contact = Contact.objects.create(
        id=contact_id or uuid.uuid4(),
        display_name=display_name,
        source=source,
        phone=phone,
        email=email,
        campaign_id=campaign_id,
        first_request_id=first_request_id,
        created_by=actor,
    )
    card = JourneyCard.objects.create(contact=contact, service_of_interest=service_of_interest)
    StageHistory.objects.create(
        card=card, card_version=card.version, to_stage=card.stage, source=stage_source, actor=actor
    )
    record_audit(
        actor=actor,
        action=AuditEvent.Action.CREATE,
        entity=contact,
        changes=asked if contact_id else None,
    )
    detect_duplicates(contact=contact)
    return selectors.get_contact(contact_id=contact.id)


@transaction.atomic
def update_contact(
    *, contact: Contact, expected_version: int, actor: User, changes: dict
) -> Contact:
    """Compare-and-swap update of contact fields; 409 on a stale version. The audit names the
    fields that changed, never their values: it outlives an erased contact (RF-22). A phone or
    email someone else has is saved and only flagged (RF-04). Only ADMIN changes the address and
    the citizen card (rgpd-tecnico.md §2, RNF-09)."""
    if {"address", "citizen_card"} & set(changes) and not actor.is_clinic_admin:
        raise PermissionDenied("Só a administração pode alterar a morada e o Cartão de Cidadão.")
    if {"phone", "email"} & set(changes):
        # Also what the contact has already: a flag names everything a pair shares, and someone
        # may be giving the other contact just that.
        indexes = [contact.phone_index, contact.email_index]
        for field in ("phone", "email"):
            if changes.get(field):
                indexes.append(blind_index(changes[field], purpose=field))
        _lock_identifiers([index for index in indexes if index])
    contact = Contact.objects.select_for_update(no_key=True).get(pk=contact.pk)
    require_available(contact=contact)
    if contact.version != expected_version:
        raise ConflictError()
    # The stored citizen card is never read, so a new number always counts as a change (RNF-09).
    changed = [
        field
        for field, value in changes.items()
        if field == "citizen_card" or getattr(contact, field) != value
    ]
    if changed:
        for field in changed:
            setattr(contact, field, changes[field])
        contact.version += 1
        contact.save(update_fields=[*changed, "version", "updated_at"])
        record_audit(
            actor=actor,
            action=AuditEvent.Action.UPDATE,
            entity=contact,
            changes={field: [REDACTED, REDACTED] for field in changed},
        )
    if {"phone", "email"} & set(changed):
        detect_duplicates(contact=contact)
    return selectors.get_contact(contact_id=contact.id)


def require_available(*, contact: Contact) -> None:
    """Refuse work on someone who left the contact list: archived, merged or erased."""
    if contact.archived_at or contact.anonymized_at or contact.merged_into_id:
        raise DomainError({"code": "contact_unavailable", "message": "Contacto indisponível."})


@transaction.atomic
def reveal_citizen_card(*, contact: Contact, actor: User, ip_address: str | None) -> str | None:
    """ADMIN only (rgpd-tecnico.md §2). Every reveal writes VIEW_SENSITIVE to the audit log."""
    if not actor.is_clinic_admin:
        raise PermissionDenied()
    record_audit(
        actor=actor,
        action=AuditEvent.Action.VIEW_SENSITIVE,
        entity=contact,
        ip_address=ip_address,
    )
    return Contact.objects.values_list("citizen_card", flat=True).get(pk=contact.pk)


@follow_merge
@transaction.atomic
def record_consent(
    *,
    purpose: ConsentRecord.Purpose,
    decision: ConsentRecord.Decision,
    policy_version: str,
    source: ConsentRecord.Source,
    contact: Contact | None = None,
    lead_submission_id: uuid.UUID | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
    actor: User | None = None,
) -> ConsentRecord:
    """Append a consent decision (RF-26), audited in the same transaction. Never edits one. After
    a merge, it is recorded for the contact that stayed."""
    if contact is not None:
        # Serialize with a merge, and with a message being sent until its durable delivery claim.
        contacts = Contact.objects.select_for_update(no_key=True).only("merged_into")
        contact = contacts.get(pk=selectors.surviving_id(contact_id=contact.pk))
        if contact.merged_into_id:
            raise ContactMerged()
    consent = ConsentRecord.objects.create(
        contact=contact,
        lead_submission_id=lead_submission_id,
        purpose=purpose,
        decision=decision,
        policy_version=policy_version,
        source=source,
        ip_address=ip_address,
        user_agent=user_agent,
        recorded_by=actor,
    )
    record_audit(
        actor=actor,
        action=AuditEvent.Action.CONSENT,
        entity=consent,
        changes={"purpose": [None, purpose], "decision": [None, decision]},
    )
    return consent


@transaction.atomic
def detect_duplicates(*, contact: Contact) -> list[DuplicateCandidate]:
    """Flag contacts sharing phone or email (RF-04). Returns the open pairs of this contact, which
    say what the two share now: nothing, once an edit sets them apart. A pair staff decided on stays
    as it was. Never merges. Channel identities are matched by messaging when an identity is linked
    (TEE-57)."""
    matches = Q(pk__in=[])
    if contact.phone_index:
        matches |= Q(phone_index=contact.phone_index)
    if contact.email_index:
        matches |= Q(email_index=contact.email_index)
    others = Contact.objects.filter(matches, anonymized_at__isnull=True, merged_into__isnull=True)
    for other_id in others.exclude(id=contact.id).values_list("id", flat=True):
        first, second = sorted([contact.id, other_id], key=str)
        DuplicateCandidate.objects.get_or_create(
            contact_a_id=first, contact_b_id=second, defaults={"reasons": []}
        )
    pairs = (
        DuplicateCandidate.objects.filter(
            Q(contact_a=contact) | Q(contact_b=contact), state=DuplicateCandidate.State.OPEN
        )
        .select_related("contact_a", "contact_b")
        .defer(
            *selectors.private_contact_fields(path="contact_a"),
            *selectors.private_contact_fields(path="contact_b"),
        )
    )
    for pair in pairs:
        shared = selectors.shared_identifiers(first=pair.contact_a, second=pair.contact_b)
        pair.reasons = shared + [why for why in pair.reasons if why not in ("PHONE", "EMAIL")]
        pair.save(update_fields=["reasons"])
    return list(pairs)


@transaction.atomic
def resolve_duplicate(
    *,
    candidate: DuplicateCandidate,
    decision: DuplicateCandidate.State,
    expected_version: int,
    actor: User,
    keep: uuid.UUID | None = None,
) -> DuplicateCandidate:
    """Staff decide on a possible duplicate (RF-04): two people, or one, and then everything goes
    to the contact in `keep`. A merge can't be undone, so the version says what staff decided on:
    a correction to either contact or its card since then conflicts, like a different answer or a
    pair that is no longer open. The same answer again changes nothing. Audited."""
    pair = {candidate.contact_a_id, candidate.contact_b_id}
    merging = decision == DuplicateCandidate.State.MERGED
    if not merging:
        keep = None
    elif keep not in pair:
        raise ValidationError({"keep": "Escolha o contacto que fica."})
    else:
        (leave,) = pair - {keep}
        kept, left = _lock_to_merge(keep, leave)
    candidate = DuplicateCandidate.objects.select_for_update().get(pk=candidate.pk)
    if (candidate.state, candidate.kept_id) == (decision, keep):
        return selectors.get_duplicate(duplicate_id=candidate.id)
    still_open = selectors.open_duplicates().filter(pk=candidate.pk, version=expected_version)
    if not still_open.exists():
        raise ConflictError()
    if merging:
        _merge(kept=kept, left=left, actor=actor)
    else:
        record_audit(
            actor=actor,
            action=AuditEvent.Action.UPDATE,
            entity=candidate,
            changes={"state": [candidate.state, decision]},
        )
    candidate.state, candidate.kept_id = decision, keep
    candidate.decided_by, candidate.decided_at = actor, timezone.now()
    candidate.save(update_fields=["state", "kept", "decided_by", "decided_at"])
    return selectors.get_duplicate(duplicate_id=candidate.id)


def _lock_to_merge(keep: uuid.UUID, leave: uuid.UUID) -> tuple[Contact, Contact]:
    """Lock both contacts and those merged into them before. Calendars come first, as in every
    appointment change: a sync holds one while it updates appointments one by one, and a booking
    relies on its contact not changing meanwhile. Whole tables, so that nobody adds a calendar
    before the merge ends, in the order a booking needs them. Pages can still read them. Then the
    phones and emails, as in an edit."""
    tables = (GoogleCalendarConnection._meta.db_table, Calendar._meta.db_table)
    with connection.cursor() as cursor:
        cursor.execute(f"LOCK TABLE {', '.join(tables)} IN EXCLUSIVE MODE")
    pair = Contact.objects.filter(pk__in=(keep, leave))
    identifiers = pair.values_list("phone_index", "email_index")
    _lock_identifiers([index for row in identifiers for index in row if index])
    family = Contact.objects.filter(Q(pk__in=(keep, leave)) | Q(merged_into__in=(keep, leave)))
    locked = {
        contact.id: contact
        for contact in family.select_for_update(no_key=True)
        .annotate(has_citizen_card=Q(citizen_card__isnull=False))
        .order_by("id")
    }
    return locked[keep], locked[leave]


def _first_touch(contact: Contact) -> dict[str, str | None]:
    """Where and when someone first came from (RF-03), as the audit stores it."""
    return {
        "source": contact.source,
        "campaign": str(contact.campaign_id) if contact.campaign_id else None,
        "entered_at": contact.entered_at.isoformat(),
    }


def _merge(*, kept: Contact, left: Contact, actor: User) -> None:
    """Move everything of `left` to `kept`; both are locked. Consents and stage history can't
    change, so they stay where they were written and `kept` is read together with them."""
    from apps.journey.services import merge_cards

    now = timezone.now()
    first_consultations = (
        Appointment.objects.filter(contact__in=[kept, left], is_first_consultation=True)
        .exclude(state="CANCELLED")
        .order_by("starts_at", "id")
    )
    for appointment in first_consultations[1:]:
        appointment.is_first_consultation = False
        appointment.save(update_fields=["is_first_consultation", "updated_at"])
        record_audit(
            actor=actor,
            action=AuditEvent.Action.UPDATE,
            entity=appointment,
            changes={"is_first_consultation": [True, False]},
        )
    # An appointment keeps its version: its confirmation and reminder belong to it.
    for rows in (left.appointments, left.notes, left.lead_submissions):
        rows.update(contact=kept, updated_at=now)
    # A page that still shows these with `left` must not change them unseen.
    for rows in (left.channel_identities, left.follow_ups):
        rows.update(contact=kept, version=F("version") + 1, updated_at=now)
    merge_cards(kept=kept, left=left, actor=actor)  # while each still has its own history
    left.merged_from.update(merged_into=kept, updated_at=now)

    first = min(kept, left, key=lambda contact: contact.entered_at)
    before, after = _first_touch(kept), _first_touch(first)
    changes = {
        field: [before[field], after[field]] for field in after if before[field] != after[field]
    }
    for field in ("source", "campaign_id", "first_request_id", "entered_at"):
        setattr(kept, field, getattr(first, field))
    lacking = [
        field
        for field in ("phone", "email", "address")
        if getattr(left, field) and not getattr(kept, field)
    ]
    for field in lacking:
        setattr(kept, field, getattr(left, field))
    left.merged_into = kept
    for contact, fields in (
        (kept, ["source", "campaign", "first_request", "entered_at", *lacking]),
        (left, ["merged_into"]),
    ):
        contact.version += 1
        contact.save(update_fields=[*fields, "version", "updated_at"])
    if left.has_citizen_card and not kept.has_citizen_card:
        # Copied inside the database, so nobody reads the number (RNF-09).
        number = Contact.objects.filter(pk=left.pk).values("citizen_card")
        Contact.objects.filter(pk=kept.pk).update(citizen_card=number)
        lacking.append("citizen_card")
    record_audit(
        actor=actor,
        action=AuditEvent.Action.MERGE,
        entity=kept,
        changes={
            "merged_from": [None, str(left.id)],
            **changes,
            **{field: [REDACTED, REDACTED] for field in lacking},
        },
    )
    detect_duplicates(contact=kept)


def anonymize_contact(*, contact: Contact, actor: User | None) -> Contact:
    """Erase personal data in place: contact fields, lead submissions, message bodies and consent
    proof (rgpd-tecnico.md §3.1). Keeps the rows so history stays consistent. Audited."""
    raise NotImplementedError("TEE-48")


def anonymize_withdrawn_contacts(*, now: datetime) -> int:
    """Anonymize every contact due under the withdrawn-lead retention rule (RGPD §3.1)."""
    due = list(selectors.withdrawn_contacts_due_for_anonymization(now=now))
    for contact in due:
        anonymize_contact(contact=contact, actor=None)
    return len(due)
