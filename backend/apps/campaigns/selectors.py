from collections import Counter
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from django.db.models import Count, Exists, OuterRef, Q, QuerySet

from apps.contacts.models import Contact
from apps.scheduling.models import Appointment

from .models import Campaign, LeadSubmission

LISBON = ZoneInfo("Europe/Lisbon")
NO_CAMPAIGN = "Sem campanha"


def campaign_summary(*, start: date, end: date) -> list[dict]:
    """Leads and what came of them for the Campanhas screen (RF-27): a row for each campaign and
    source, those of one campaign together, the campaign with most leads first.

    A lead is a person who entered between the two days in Lisbon, both included; after a merge,
    two contacts are one. Whoever was archived or anonymized since stays a lead: most of them gave
    up. Campaign and source are those of their first touch, as in Contactos.
    `booked` had an appointment that Google has and nobody cancelled, `attended` came to one: an
    outcome nobody recorded is not attendance. A running campaign is listed even with no leads,
    and then has no source."""
    period = (
        datetime.combine(start, time.min, tzinfo=LISBON),
        datetime.combine(end, time.max, tzinfo=LISBON),
    )
    theirs = Appointment.objects.filter(contact=OuterRef("pk"))
    counted = (
        Contact.objects.filter(merged_into=None, entered_at__range=period)
        .annotate(
            has_booked=Exists(theirs.exclude(state="CANCELLED").exclude(google_event_id=None)),
            has_attended=Exists(theirs.filter(state="ATTENDED")),
        )
        .values("campaign_id", "source")
        .annotate(
            leads=Count("pk"),
            booked=Count("pk", filter=Q(has_booked=True)),
            attended=Count("pk", filter=Q(has_attended=True)),
        )
    )
    groups = list(counted.order_by())
    found = {group["campaign_id"] for group in groups}
    campaigns = {
        campaign.id: campaign
        for campaign in Campaign.objects.filter(Q(is_active=True) | Q(pk__in=found))
    }
    nobody = {"source": None, "leads": 0, "booked": 0, "attended": 0}
    groups += [{"campaign_id": campaign, **nobody} for campaign in campaigns.keys() - found]
    total = Counter()
    for group in groups:
        total[group["campaign_id"]] += group["leads"]

    def place(row):
        campaign = row["campaign"]
        # By its id too: another one can have the same name.
        return -total[campaign], row["label"], str(campaign), -row["leads"], row["source"] or ""

    rows = (_row(campaigns.get(group.pop("campaign_id")), **group) for group in groups)
    return sorted(rows, key=place)


def _row(campaign: Campaign | None, **people) -> dict:
    return {
        "campaign": campaign and campaign.id,
        "label": campaign.label if campaign else NO_CAMPAIGN,
        "source_system": campaign and campaign.source_system,
        "external_campaign_id": campaign and campaign.external_campaign_id,
        **people,
    }


def submissions_to_review() -> QuerySet[LeadSubmission]:
    raise NotImplementedError("TEE-29")


def active_campaigns() -> QuerySet[Campaign]:
    return Campaign.objects.filter(is_active=True).order_by("label")
