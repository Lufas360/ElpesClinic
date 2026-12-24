"""Lead intake (RF-01, RF-18, RF-19, RF-25, RF-26, RNF-03).

`submit_lead` is the reference implementation for features: validated input in, one atomic
service call, idempotent per key, personal data encrypted, everything audited.
"""

import hashlib
import json
from dataclasses import dataclass

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.contacts import services as contacts
from apps.contacts.models import ConsentRecord, LeadSource
from apps.core.errors import ConflictError
from apps.journey.models import ClinicService, StageHistory

from .models import Campaign, LeadSubmission

UTM_FIELDS = ("utm_source", "utm_medium", "utm_campaign", "utm_content", "utm_term")
CAMPAIGN_SYSTEM = {
    LeadSubmission.Source.LANDING_PAGE: Campaign.SourceSystem.LANDING_PAGE,
    LeadSubmission.Source.WEBSITE_FORM: Campaign.SourceSystem.WEBSITE,
    LeadSubmission.Source.META_LEAD_FORM: Campaign.SourceSystem.META,
}

# How a link says that it is from an ad on Meta: the names of its sites, and the short ones that
# {{site_source_name}} puts in the link of an ad.
META_UTM_SOURCES = {
    "meta",
    "facebook",
    "fb",
    "instagram",
    "ig",
    "messenger",
    "msg",
    "threads",
    "th",
    "an",
}


@dataclass(frozen=True)
class LeadResult:
    submission: LeadSubmission
    created: bool


def _payload_hash(fields: dict) -> str:
    canonical = json.dumps(fields, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode()).hexdigest()


def submit_lead(
    *,
    source: LeadSubmission.Source,
    idempotency_key: str,
    name: str,
    phone: str | None,
    email: str | None,
    privacy_accepted: bool,
    marketing_opt_in: bool,
    policy_version: str,
    source_form: str = "",
    service_code: str | None = None,
    utm: dict | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> LeadResult:
    """Store the submission, create the contact and its card in NOVO_CONTACTO, record both
    consent decisions and flag duplicates, all at once (RF-01, RF-26). The same key with the
    same payload returns the original; with a different payload it raises ConflictError and
    changes nothing (RNF-03). Phone and email must already be normalized."""
    if not privacy_accepted:
        raise ValueError("Privacy terms must be accepted before calling submit_lead.")
    utm = {key: value for key, value in (utm or {}).items() if key in UTM_FIELDS and value}
    fields = {
        "name": name,
        "phone": phone,
        "email": email,
        "service": service_code,
        "marketing_opt_in": marketing_opt_in,
        "policy_version": policy_version,
        "source_form": source_form,
        **utm,
    }
    digest = _payload_hash(fields)

    existing = LeadSubmission.objects.filter(source=source, idempotency_key=idempotency_key)
    if existing.exists():
        return _replay(existing.get(), digest)
    try:
        submission = _intake(
            source=source,
            idempotency_key=idempotency_key,
            digest=digest,
            name=name,
            phone=phone,
            email=email,
            marketing_opt_in=marketing_opt_in,
            policy_version=policy_version,
            source_form=source_form,
            service_code=service_code,
            utm=utm,
            ip_address=ip_address,
            user_agent=user_agent,
        )
    except IntegrityError:
        # A concurrent request with the same key won the race; anything else is a real error.
        winner = existing.first()
        if winner is None:
            raise
        return _replay(winner, digest)
    return LeadResult(submission, created=True)


def _replay(submission: LeadSubmission, digest: str) -> LeadResult:
    if submission.payload_hash != digest:
        raise ConflictError(
            {"code": "idempotency_conflict", "message": "Pedido repetido com dados diferentes."}
        )
    return LeadResult(submission, created=False)


def _campaign_for(source: LeadSubmission.Source, utm: dict) -> Campaign | None:
    """The running campaign that the link of a form names. An ad on Meta can lead to our own page:
    its campaign is found too, and comes first when the link says that it is an ad there, but never
    when it says that it is from elsewhere (RF-29)."""
    if not utm.get("utm_campaign"):
        return None
    systems = [CAMPAIGN_SYSTEM[source], Campaign.SourceSystem.META]
    said = utm.get("utm_source", "").strip().lower()
    if said in META_UTM_SOURCES:
        systems.reverse()
    elif said:
        systems.remove(Campaign.SourceSystem.META)
    named = Campaign.objects.filter(
        source_system__in=systems, utm_campaign=utm["utm_campaign"], is_active=True
    )
    return min(named, key=lambda campaign: systems.index(campaign.source_system), default=None)


@transaction.atomic
def _intake(
    *,
    source,
    idempotency_key,
    digest,
    name,
    phone,
    email,
    marketing_opt_in,
    policy_version,
    source_form,
    service_code,
    utm,
    ip_address,
    user_agent,
):
    service = ClinicService.objects.filter(code=service_code, is_active=True).first()
    campaign = _campaign_for(source, utm)
    submission = LeadSubmission.objects.create(
        source=source,
        source_form=source_form,
        idempotency_key=idempotency_key,
        payload_hash=digest,
        submitted_name=name,
        submitted_phone=phone,
        submitted_email=email,
        submitted_service=service,
        campaign=campaign,
        **utm,
    )
    contact = contacts.create_contact(
        display_name=name,
        source=LeadSource(source),
        phone=phone,
        email=email,
        campaign_id=campaign.id if campaign else None,
        service_of_interest=service,
        stage_source=StageHistory.Source.LEAD_INTAKE,
    )
    consent = {
        "contact": contact,
        "lead_submission_id": submission.id,
        "policy_version": policy_version,
        "source": ConsentRecord.Source(source),
        "ip_address": ip_address,
        "user_agent": user_agent,
    }
    contacts.record_consent(
        purpose=ConsentRecord.Purpose.PRIVACY_TERMS,
        decision=ConsentRecord.Decision.GRANTED,
        **consent,
    )
    contacts.record_consent(
        purpose=ConsentRecord.Purpose.MARKETING,
        decision=ConsentRecord.Decision.GRANTED
        if marketing_opt_in
        else ConsentRecord.Decision.DECLINED,
        **consent,
    )
    submission.contact, submission.state = contact, LeadSubmission.State.PROCESSED
    submission.processed_at = timezone.now()
    submission.save(update_fields=["contact", "state", "processed_at", "updated_at"])
    return submission


def process_meta_lead(*, leadgen_id: str) -> LeadSubmission:
    """Fetch a Meta lead form submission and run it through intake once (RF-25)."""
    raise NotImplementedError("TEE-29")
