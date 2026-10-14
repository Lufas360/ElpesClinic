from datetime import date

from django.db.models import QuerySet

from .models import Campaign, LeadSubmission


def campaign_summary(*, start: date, end: date) -> list[dict]:
    """Leads and conversions by source and campaign for the Campanhas screen (RF-27)."""
    raise NotImplementedError("TEE-29")


def submissions_to_review() -> QuerySet[LeadSubmission]:
    raise NotImplementedError("TEE-29")


def active_campaigns() -> QuerySet[Campaign]:
    return Campaign.objects.filter(is_active=True).order_by("label")
