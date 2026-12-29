"""Contact writes (RF-01–RF-04, RF-26, RNF-09). Writes that touch several rows are atomic.

Unbuilt functions raise NotImplementedError (the API answers 501) and name their Linear issue.
"""

import uuid
from datetime import datetime

from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from django.db import connection, transaction
from django.db.models import Q
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.accounts.models import User
from apps.core.crypto import REDACTED, blind_index
from apps.core.errors import ConflictError, DomainError
from apps.core.models import AuditEvent
from apps.core.services import record_audit
from apps.journey.models import ClinicService, JourneyCard, StageHistory

from . import selectors
from .models import ConsentRecord, Contact, DuplicateCandidate, LeadSource
from .normalize import normalize_email, normalize_phone


def _lock_identifiers(contact_indexes: list[str]) -> None:
    """Serialize creators of contacts sharing a phone or email until commit, so duplicate
    detection always sees the other row (RF-04)."""
    with connection.cursor() as cursor:
        for value in sorted(contact_indexes):
            cursor.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", [value])


@transaction.atomic
def create_contact(
    *,
    display_name: str,
    source: LeadSource,
    phone: str | None = None,
    email: str | None = None,
    campaign_id: uuid.UUID | None = None,
    service_of_interest: ClinicService | None = None,
    stage_source: StageHistory.Source = StageHistory.Source.MANUAL,
    actor: User | None = None,
) -> Contact:
    """Create a contact and its journey card together (RF-02, RF-05), audit it, and flag
    possible duplicates (RF-04). Phone and email must already be valid."""
    _lock_identifiers(
        [
            blind_index(value, purpose=purpose)
            for value, purpose in ((phone, "phone"), (email, "email"))
            if value
        ]
    )
    if service_of_interest is not None and not (
        ClinicService.objects.select_for_update(no_key=True)
        .filter(pk=service_of_interest.pk, is_active=True)
        .exists()
    ):
        raise DomainError({"code": "service_unavailable", "message": "Serviço indisponível."})
    contact = Contact.objects.create(
        display_name=display_name,
        source=source,
        phone=phone,
        email=email,
        campaign_id=campaign_id,
        created_by=actor,
    )
    card = JourneyCard.objects.create(contact=contact, service_of_interest=service_of_interest)
    StageHistory.objects.create(
        card=card, card_version=card.version, to_stage=card.stage, source=stage_source, actor=actor
    )
    record_audit(actor=actor, action=AuditEvent.Action.CREATE, entity=contact)
    detect_duplicates(contact=contact)
    return selectors.get_contact(contact_id=contact.id)


@transaction.atomic
def update_contact(
    *, contact: Contact, expected_version: int, actor: User, changes: dict
) -> Contact:
    """Compare-and-swap update of contact fields; 409 on a stale version. Phone and email are
    normalized before locking and comparison. The audit names the fields that changed, never their
    values: it outlives an erased contact (RF-22). A phone or email someone else has is saved and
    only flagged (RF-04). Only ADMIN changes the address and the citizen card (rgpd-tecnico.md §2,
    RNF-09)."""
    if {"address", "citizen_card"} & set(changes) and not actor.is_clinic_admin:
        raise PermissionDenied("Só a administração pode alterar a morada e o Cartão de Cidadão.")
    normalized = dict(changes)
    if "phone" in normalized and normalized["phone"] is not None:
        phone = normalize_phone(normalized["phone"])
        if phone is None:
            raise ValidationError({"phone": "Número de telefone inválido."})
        normalized["phone"] = phone
    if "email" in normalized and normalized["email"] is not None:
        email = normalize_email(normalized["email"])
        if email is not None:
            try:
                validate_email(email)
            except DjangoValidationError:
                email = None
        if email is None:
            raise ValidationError({"email": "Email inválido."})
        normalized["email"] = email
    if {"phone", "email"} & set(normalized):
        # Also what the contact has already: a flag names everything a pair shares, and someone
        # may be giving the other contact just that.
        indexes = [contact.phone_index, contact.email_index]
        for field in ("phone", "email"):
            if normalized.get(field):
                indexes.append(blind_index(normalized[field], purpose=field))
        _lock_identifiers([index for index in indexes if index])
    contact = Contact.objects.select_for_update(no_key=True).get(pk=contact.pk)
    require_available(contact=contact)
    if contact.version != expected_version:
        raise ConflictError()
    # The stored citizen card is never read, so a new number always counts as a change (RNF-09).
    changed = [
        field
        for field, value in normalized.items()
        if field == "citizen_card" or getattr(contact, field) != value
    ]
    if changed:
        for field in changed:
            setattr(contact, field, normalized[field])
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
    """Append a consent decision (RF-26), audited in the same transaction. Never edits one."""
    if contact is not None and purpose in {
        ConsentRecord.Purpose.MESSAGING,
        ConsentRecord.Purpose.REMINDERS,
    }:
        # Serialize with notification admission until its durable delivery claim.
        Contact.objects.select_for_update(no_key=True).get(pk=contact.pk)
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
    others = Contact.objects.filter(matches, anonymized_at__isnull=True)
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


def resolve_duplicate(
    *, candidate: DuplicateCandidate, decision: DuplicateCandidate.State, actor: User
) -> DuplicateCandidate:
    """Staff decide: not a duplicate, or merge (moves history to the kept contact). Audited."""
    raise NotImplementedError("TEE-58")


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
