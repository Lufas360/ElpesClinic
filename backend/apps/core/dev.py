from datetime import timedelta
from zlib import crc32

from django.conf import settings
from django.contrib.auth import get_user_model, login
from django.core.exceptions import ImproperlyConfigured
from django.utils import timezone


def _only_in_development():
    if settings.APP_ENV != "development" or settings.INTEGRATIONS != "fake":
        raise ImproperlyConfigured("Only available in fake development mode.")


def development_calendar():
    """Rebuild the fictional provider after a local process restart; never used in production."""
    from apps.integrations.calendar import CalendarEvent, FakeCalendar
    from apps.scheduling.models import Appointment

    _only_in_development()
    provider = FakeCalendar()
    for row in Appointment.objects.select_related("calendar", "service").exclude(
        google_event_id=None
    ):
        provider.restore_event(
            calendar_id=row.calendar.google_calendar_id,
            request_key=row.client_request_key,
            event=CalendarEvent(
                row.google_event_id,
                row.google_etag or "",
                row.service.label if row.service_id else "Consulta",
                row.starts_at,
                row.ends_at,
                row.state == "CANCELLED",
            ),
        )
    return provider


def development_ads():
    """Meta's side of the campaigns in the local database, made up again after each restart: running
    or paused as they were, 10 € a day, and the same invented numbers for each day of a year."""
    from apps.campaigns.models import Campaign
    from apps.integrations.ads import AdCampaign, CampaignInsight, FakeAds

    _only_in_development()
    provider, today = FakeAds(), timezone.localdate()
    for row in Campaign.objects.filter(source_system="META").exclude(external_campaign_id=None):
        campaign_id = row.external_campaign_id
        status = "ACTIVE" if row.is_active else "PAUSED"
        provider.campaigns[campaign_id] = AdCampaign(
            campaign_id=campaign_id,
            name=row.label,
            objective="OUTCOME_LEADS",
            status=status,
            delivery=status,
            daily_budget_cents=1000,
            lifetime_budget_cents=None,
            created_at=row.created_at,
            updated_at=row.created_at,
        )
        for day in (today - timedelta(days=ago) for ago in range(365)):
            chance = crc32(f"{campaign_id} {day}".encode())
            reach, spend_cents = 80 + chance % 320, 600 + chance // 320 % 400
            numbers = CampaignInsight(campaign_id, spend_cents, reach, clicks=reach // 20)
            provider.add_day(day=day, insight=numbers)
    return provider


class DevAutoLoginMiddleware:
    """Development only: sign requests in as DEV_AUTO_LOGIN_USER until TEE-7 adds sign-in.

    settings.py installs this only when APP_ENV is development and refuses it elsewhere.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not request.user.is_authenticated:
            user = (
                get_user_model()
                .objects.filter(username=settings.DEV_AUTO_LOGIN_USER, is_active=True)
                .first()
            )
            if user:
                login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        return self.get_response(request)
