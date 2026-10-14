"""Contact writes (RF-01–RF-04, RF-26, RNF-09). Writes that touch several rows are atomic.

Unbuilt functions raise NotImplementedError (the API answers 501) and name their Linear issue.
"""

import uuid
from datetime import datetime

from apps.accounts.models import User

from . import selectors
from .models import ConsentRecord, Contact, DuplicateCandidate, LeadSource


def create_contact(
    *,
    display_name: str,
    source: LeadSource,
    phone: str | None = None,
    email: str | None = None,
    actor: User | None = None,
) -> Contact:
    """Create a contact and its journey card together (RF-02, RF-05), audit it, and flag
    possible duplicates (RF-04). Phone and email must already be valid."""
    raise NotImplementedError("TEE-58")


def update_contact(
    *, contact: Contact, expected_version: int, actor: User, changes: dict
) -> Contact:
    """Compare-and-swap update of contact fields; 409 on a stale version. Audited (RF-22)."""
    raise NotImplementedError("TEE-58")


def reveal_citizen_card(*, contact: Contact, actor: User, ip_address: str | None) -> str | None:
    """ADMIN only (rgpd-tecnico.md §2). Every reveal writes VIEW_SENSITIVE to the audit log."""
    raise NotImplementedError("TEE-58")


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
    """Append a consent decision (RF-26). Never edits an earlier one."""
    raise NotImplementedError("TEE-29")


def detect_duplicates(*, contact: Contact) -> list[DuplicateCandidate]:
    """Flag contacts sharing phone, email or channel identity (RF-04). Never merges."""
    raise NotImplementedError("TEE-58")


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
