"""Contact writes (RF-01–RF-04, RF-26, RNF-09). Writes that touch several rows are atomic.

Unbuilt functions raise NotImplementedError (the API answers 501) and name their Linear issue.
"""

import uuid
from datetime import datetime

from django.db import connection, transaction
from django.db.models import Q
from rest_framework.exceptions import PermissionDenied

from apps.accounts.models import User
from apps.core.crypto import blind_index
from apps.core.models import AuditEvent
from apps.core.services import record_audit
from apps.journey.models import ClinicService, JourneyCard, StageHistory

from . import selectors
from .models import ConsentRecord, Contact, DuplicateCandidate, LeadSource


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
    return contact


def update_contact(
    *, contact: Contact, expected_version: int, actor: User, changes: dict
) -> Contact:
    """Compare-and-swap update of contact fields; 409 on a stale version. Audited (RF-22)."""
    raise NotImplementedError("TEE-58")


def reveal_citizen_card(*, contact: Contact, actor: User, ip_address: str | None) -> str | None:
    """ADMIN only (rgpd-tecnico.md §2). Every reveal writes VIEW_SENSITIVE to the audit log."""
    raise NotImplementedError("TEE-58")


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
    """Flag contacts sharing phone or email (RF-04). Never merges. Channel identities are
    matched by messaging when an identity is linked (TEE-57)."""
    matches = Q()
    if contact.phone_index:
        matches |= Q(phone_index=contact.phone_index)
    if contact.email_index:
        matches |= Q(email_index=contact.email_index)
    if not matches:
        return []
    others = Contact.objects.filter(matches, anonymized_at__isnull=True).exclude(id=contact.id)
    candidates = []
    for other in others:
        reasons = [
            reason
            for reason, field in (("PHONE", "phone_index"), ("EMAIL", "email_index"))
            if getattr(contact, field) and getattr(contact, field) == getattr(other, field)
        ]
        first, second = sorted([contact, other], key=lambda c: str(c.id))
        candidate, _ = DuplicateCandidate.objects.get_or_create(
            contact_a=first, contact_b=second, defaults={"reasons": reasons}
        )
        candidates.append(candidate)
    return candidates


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


@transaction.atomic
def export_contacts(*, actor: User, ip_address: str | None = None) -> list[Contact]:
    """ADMIN-only contact export excluding Cartão de Cidadão; writes an EXPORT audit event
    (rgpd-tecnico.md §2 and §4.2, RNF-09)."""
    if not actor or not actor.is_active or not actor.is_clinic_admin:
        raise PermissionDenied("Só a administração pode exportar contactos.")
    rows = list(selectors.exportable_contacts())
    record_audit(
        actor=actor,
        action=AuditEvent.Action.EXPORT,
        entity=actor,
        changes={
            "resource": [None, "contacts"],
            "count": [None, len(rows)],
            "includes_citizen_card": [None, False],
        },
        ip_address=ip_address,
    )
    return rows
