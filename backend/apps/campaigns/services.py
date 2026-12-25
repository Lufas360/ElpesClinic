"""Lead intake (RF-01, RF-18, RF-19, RF-25, RF-26, RNF-03) and the clinic's ad campaigns (RF-28,
RF-29).

`submit_lead` is the reference implementation for features: validated input in, one atomic
service call, idempotent per key, personal data encrypted, everything audited.

Meta keeps the ad campaigns. They are read from there each time, and a change counts once Meta has
confirmed it (R-PROVIDER-WRITES). A `Campaign` stands for each one here, for its leads to belong to.
"""

import hashlib
import json
import uuid
from collections.abc import Collection, Iterable
from dataclasses import asdict, dataclass
from datetime import date

from django.db import IntegrityError, transaction
from django.db.models import OuterRef, Q, Subquery, Value
from django.db.models.functions import Coalesce, Lower, Trim
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import APIException, ValidationError

from apps.accounts.models import User
from apps.contacts import services as contacts
from apps.contacts.models import ConsentRecord, Contact, LeadSource
from apps.core.errors import ConflictError, DomainError, OutcomeUnknown
from apps.core.models import AuditEvent
from apps.core.services import record_audit
from apps.integrations import providers
from apps.integrations.ads import AdAccount, AdCampaign, CampaignChanges, CampaignDraft
from apps.integrations.errors import ProviderError, ProviderUnavailable
from apps.journey.models import ClinicService, StageHistory

from .models import AdCampaignRequest, Campaign, LeadSubmission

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

META = Campaign.SourceSystem.META
META_FIELDS = {"daily_budget": "daily_budget_cents", "lifetime_budget": "lifetime_budget_cents"}
ADS_FAILURES = {
    "ads_rejected": "A Meta não aceitou o pedido. Reveja-o e tente novamente.",
    "ads_throttled": "A Meta recebeu demasiados pedidos e não fez nada. "
    "Tente novamente daqui a alguns minutos.",
    "meta_authorization_required": "A Meta já não autoriza a ligação aos anúncios. "
    "Contacte a administração.",
    "meta_not_configured": "A ligação aos anúncios da Meta não está configurada. "
    "Contacte a administração.",
    "provider_not_found": "Esta campanha já não existe na Meta.",
    "provider_unavailable": "A Meta não respondeu e nada foi alterado. Tente novamente.",
}
OTHER_BUDGET = (
    "Esta campanha não tem este tipo de orçamento. Altere-o no Gestor de anúncios da Meta."
)
UNKNOWN = {"outcome": [None, "UNKNOWN"]}
CONFIRMED = {"outcome": ["UNKNOWN", "CONFIRMED"]}
OTHER_REQUEST = {"code": "idempotency_conflict", "message": "Pedido repetido com dados diferentes."}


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
        raise ConflictError(OTHER_REQUEST)
    return LeadResult(submission, created=False)


def _campaign_for(source: LeadSubmission.Source, utm: dict) -> Campaign | None:
    """The running campaign that the link of a form names. An ad on Meta can lead to our own page:
    its campaign is found too, by Meta's id as well, and comes first when the link says that it is
    an ad there, but never when it says that it is from elsewhere (RF-29). Someone may have clicked
    before the ad was paused."""
    name = utm.get("utm_campaign")
    if not name:
        return None
    systems = [CAMPAIGN_SYSTEM[source], META]
    said = utm.get("utm_source", "").strip().lower()
    if said in META_UTM_SOURCES:
        systems.reverse()
    elif said:
        systems.remove(META)
    named = Campaign.objects.filter(
        Q(source_system=META, external_campaign_id=name)
        | Q(source_system=META, utm_campaign=name)
        | Q(is_active=True, utm_campaign=name),
        source_system__in=systems,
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
        first_request_id=submission.id,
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


def refresh_ad_campaigns() -> tuple[AdAccount, list[AdCampaign]]:
    """The clinic's ad account and its campaigns as Meta has them now, newest first. Each gets a
    `Campaign` here, with its name, active while it runs, and the leads that came before that."""
    asked_at, ads = timezone.now(), providers.ads()
    try:
        account, campaigns = ads.account(), ads.list_campaigns()
    except ProviderError as error:
        raise _ads_failure(error) from error
    _keep(campaigns)
    on_meta = {campaign.campaign_id: campaign for campaign in campaigns}
    ours = Campaign.objects.filter(source_system=META).exclude(external_campaign_id=None)
    for row in ours.filter(updated_at__lt=asked_at):  # not over a change made here since then
        _follow(row, on_meta.get(row.external_campaign_id))
    _credit_earlier_leads()
    return account, sorted(campaigns, key=lambda campaign: campaign.created_at, reverse=True)


def ad_metrics(*, start: date, end: date) -> dict:
    """What each ad campaign spent and did between the two days, both included, by the account's
    clock (RF-29). Meta leaves out a campaign that it showed to nobody, and that one gets zeros. An
    archived campaign isn't in Meta's list, nor here."""
    account, campaigns = refresh_ad_campaigns()
    try:
        counted = providers.ads().campaign_insights(start=start, end=end)
    except ProviderError as error:
        raise _ads_failure(error) from error
    numbers = {insight.campaign_id: asdict(insight) for insight in counted}
    unseen = {"spend_cents": 0, "reach": 0, "clicks": 0}
    return {
        "currency": account.currency,
        "campaigns": [
            {"name": campaign.name, "campaign_id": campaign.campaign_id}
            | numbers.get(campaign.campaign_id, unseen)
            for campaign in campaigns
        ],
    }


def create_ad_campaign(
    *, request_key: uuid.UUID, name: str, objective: str, daily_budget_cents: int, actor: User
) -> AdCampaign:
    """Make a campaign on Meta, paused. The page chooses `request_key`: when an answer was lost,
    the same request again returns the campaign that Meta made the first time."""
    draft = CampaignDraft(name=name, objective=objective, daily_budget_cents=daily_budget_cents)
    asked = {field: [None, value] for field, value in asdict(draft).items()}
    # Kept before Meta hears of it: the server can stop while it waits for the answer.
    AdCampaignRequest.objects.get_or_create(id=request_key, defaults={"asked": asdict(draft)})
    with transaction.atomic():
        request = AdCampaignRequest.objects.select_for_update().get(id=request_key)
        if request.asked != asdict(draft):
            raise ConflictError(OTHER_REQUEST)
        if request.campaign:
            return _made_before(request)
        try:
            made = providers.ads().create_campaign(
                draft=draft, request_key=request_key, first_asked_at=request.created_at
            )
        except ProviderError as error:
            if not _may_have_happened(error):
                raise _ads_failure(error, sent=asked) from error
            made, entity, changes = None, request, asked | UNKNOWN
        else:
            _keep([made])
            request.campaign = entity = Campaign.objects.get(
                source_system=META, external_campaign_id=made.campaign_id
            )
            request.save(update_fields=["campaign", "updated_at"])
            changes = asked
        record_audit(actor=actor, action=AuditEvent.Action.CREATE, entity=entity, changes=changes)
    if made is None:
        raise OutcomeUnknown()
    return made


def _made_before(request: AdCampaignRequest) -> AdCampaign:
    """The campaign of a confirmed request, as it was made when Meta can't say how it is now."""
    ours = request.campaign
    try:
        return providers.ads().get_campaign(campaign_id=ours.external_campaign_id)
    except ProviderError:
        return AdCampaign(
            campaign_id=ours.external_campaign_id,
            **request.asked,
            status="PAUSED",
            delivery="PAUSED",
            lifetime_budget_cents=None,
            created_at=ours.created_at,
            updated_at=ours.created_at,
        )


def change_ad_campaign(
    *, campaign_id: str, expected_version: str, changes: CampaignChanges, actor: User
) -> AdCampaign:
    """Send Meta the values that differ from what it has now. A page that saw something else gets
    a 409, unless all it asks for is there already: that also confirms a change whose answer was
    lost, without making it again. Meta has no writes that depend on what was read, so what someone
    changes in Ads Manager in the instant between the two isn't noticed."""
    with transaction.atomic():
        row = _lock_ad(campaign_id)
        now = _on_meta(campaign_id)
        _follow(row, now, actor=actor)
        try:
            return _change(row, now, expected_version, changes, actor)
        except APIException as error:
            failure = error  # raised after the commit, which keeps what Meta has shown
    raise failure


def _change(
    row: Campaign, now: AdCampaign, expected_version: str, changes: CampaignChanges, actor: User
) -> AdCampaign:
    changes = {field: value for field, value in changes.items() if getattr(now, field) != value}
    if not changes:
        return now
    if now.version != expected_version:
        raise ConflictError()
    for budget in META_FIELDS.values():
        if budget in changes and getattr(now, budget) is None:
            raise ValidationError({budget: [OTHER_BUDGET]})
    asked = {field: [getattr(now, field), value] for field, value in changes.items()}
    try:
        changed = providers.ads().update_campaign(campaign=now, changes=changes)
    except ProviderError as error:
        if not _may_have_happened(error):
            raise _ads_failure(error, sent=changes) from error
        others = [lost for lost in row.lost_changes if lost != asked]
        _keep_change(row, asked | UNKNOWN, actor, lost_changes=[*others, asked])
        raise OutcomeUnknown() from error
    still_open = _without(row.lost_changes, changes)
    _keep_change(row, asked, actor, lost_changes=still_open, **_as_on_meta(changed))
    return changed


def _keep_change(row: Campaign, changes: dict, actor: User, **news) -> None:
    Campaign.objects.filter(pk=row.pk).update(**news, updated_at=timezone.now())
    record_audit(actor=actor, action=AuditEvent.Action.UPDATE, entity=row, changes=changes)


def _without(lost_changes: list[dict], made: CampaignChanges) -> list[dict]:
    """What stays unknown once Meta has made another change: nothing of what that one set, and
    nothing of a change that it replaced in part, which can't show as a whole any more."""
    still_open = [
        {field: values for field, values in lost.items() if field not in made}
        for lost in lost_changes
        if all(made.get(field, asked) == asked for field, (_, asked) in lost.items())
    ]
    return [lost for lost in still_open if lost]


def _on_meta(campaign_id: str) -> AdCampaign:
    try:
        return providers.ads().get_campaign(campaign_id=campaign_id)
    except ProviderError as error:
        raise _ads_failure(error) from error


def _as_on_meta(campaign: AdCampaign) -> dict:
    return {"label": campaign.name[:200], "is_active": campaign.status == "ACTIVE"}


@transaction.atomic
def _follow(row: Campaign, campaign: AdCampaign | None, *, actor: User | None = None) -> None:
    """Bring our row in line with what Meta has, unless it changed since it was read. None stands
    for an archived campaign. When Meta has all of a change whose answer was lost, it was made."""
    news = _as_on_meta(campaign) if campaign else {"is_active": False}
    made = [
        lost
        for lost in row.lost_changes
        if campaign and all(getattr(campaign, field) == new for field, (_, new) in lost.items())
    ]
    news["lost_changes"] = [lost for lost in row.lost_changes if lost not in made]
    if all(getattr(row, field) == value for field, value in news.items()):
        return
    same = Campaign.objects.filter(pk=row.pk, updated_at=row.updated_at)
    if not same.update(**news, updated_at=timezone.now()):
        return
    row.lost_changes = news["lost_changes"]
    for lost in made:
        record_audit(
            actor=actor, action=AuditEvent.Action.UPDATE, entity=row, changes=lost | CONFIRMED
        )


def _keep(campaigns: Iterable[AdCampaign]) -> None:
    """Add a row for each campaign that has none yet."""
    Campaign.objects.bulk_create(
        [
            Campaign(
                source_system=META,
                external_campaign_id=campaign.campaign_id,
                **_as_on_meta(campaign),
            )
            for campaign in campaigns
        ],
        ignore_conflicts=True,
    )


def _lock_ad(campaign_id: str) -> Campaign:
    """Our row of a campaign, held until Meta has answered. Whoever comes meanwhile with another
    change gets a 409, but people who come from the ad don't wait: its key isn't locked."""
    rows = Campaign.objects.filter(source_system=META, external_campaign_id=campaign_id)
    row = rows.select_for_update(no_key=True, skip_locked=True).first()
    if row is None:
        get_object_or_404(rows)
        raise ConflictError()
    return row


@transaction.atomic
def _credit_earlier_leads() -> None:
    """People can come from an ad before the app has seen its campaign, when that was made in Ads
    Manager. Their requests get it now, as `_campaign_for` would have found it: also those that one
    of our own pages has meanwhile, when their link says that it is an ad on Meta, and those that
    aren't anybody's yet. So do the people themselves, if they came with that request (RF-03)."""
    ad = Campaign.objects.filter(
        Q(external_campaign_id=OuterRef("utm_campaign")) | Q(utm_campaign=OuterRef("utm_campaign")),
        source_system=META,
    ).values("id")[:1]
    said = Lower(Trim(Coalesce("utm_source", Value(""))))
    waiting = (
        LeadSubmission.objects.annotate(ad=Subquery(ad), said=said)
        .filter(
            Q(said="", campaign=None)
            | Q(said__in=META_UTM_SOURCES) & ~Q(campaign__source_system=META)
        )
        .exclude(ad=None)
        .only("contact", "campaign")
    )
    # Contacts are locked before their requests, as in a merge.
    people = Contact.objects.select_for_update().filter(pk__in=waiting.values("contact"))
    ids = list(people.order_by("id").values_list("id", flat=True))
    for request in waiting.filter(Q(contact=None) | Q(contact__in=ids)):
        before, now, person = request.campaign_id, timezone.now(), request.contact_id
        # As it was read: nothing holds a request without a contact.
        requests = LeadSubmission.objects.filter(pk=request.pk, contact=person, campaign=before)
        newcomers = Contact.objects.filter(pk=person, campaign=before, first_request=request.pk)
        for rows, entity in ((requests, request), (newcomers, Contact(pk=person))):
            if rows.update(campaign=request.ad, updated_at=now):
                record_audit(
                    actor=None,
                    action=AuditEvent.Action.UPDATE,
                    entity=entity,
                    changes={"campaign": [before and str(before), str(request.ad)]},
                )


def _may_have_happened(error: ProviderError) -> bool:
    return isinstance(error, ProviderUnavailable) and error.dispatched


def _ads_failure(error: ProviderError, *, sent: Collection[str] = ()) -> APIException:
    """What staff are told when nothing was done: in Meta's own words when it has some, and beside
    the value that it blames when that is one of those `sent`."""
    says = getattr(error, "user_message", "") or ADS_FAILURES.get(
        error.code, ADS_FAILURES["ads_rejected"]
    )
    blamed = getattr(error, "field", None)
    field = META_FIELDS.get(blamed, blamed)
    if field in sent:
        return ValidationError({field: [says]})
    return DomainError({"code": error.code, "message": says})
