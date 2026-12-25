import uuid
from datetime import UTC, date, datetime, timedelta

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.utils import timezone

from apps.campaigns.models import Campaign
from apps.campaigns.services import create_ad_campaign, refresh_ad_campaigns
from apps.core.dev import development_ads, development_calendar
from apps.core.errors import OutcomeUnknown
from apps.integrations import providers
from apps.integrations.ads import CampaignDraft
from apps.integrations.errors import ProviderUnavailable

pytestmark = pytest.mark.django_db


@pytest.fixture
def campaign():
    Campaign.objects.create(source_system="LANDING_PAGE", label="Outono", utm_campaign="outono")
    return Campaign.objects.create(
        source_system="META", label="Verão fictício", external_campaign_id="120210000000000005"
    )


@pytest.mark.parametrize(("runs", "status"), [(True, "ACTIVE"), (False, "PAUSED")])
def test_after_a_restart_the_campaigns_are_there_with_the_same_numbers(
    settings, campaign, runs, status
):
    settings.APP_ENV = "development"
    Campaign.objects.filter(pk=campaign.pk).update(is_active=runs)
    week = {"start": date(2026, 9, 18), "end": date(2026, 9, 24)}
    providers.reset()

    ads = providers.ads()

    providers.reset()
    (known,) = ads.list_campaigns()
    assert (known.campaign_id, known.name, known.status, known.delivery) == (
        campaign.external_campaign_id,
        campaign.label,
        status,
        status,
    )
    assert known.created_at == datetime(2026, 9, 24, 9, tzinfo=UTC)
    (numbers,) = ads.campaign_insights(**week)
    assert min(numbers.spend_cents, numbers.reach, numbers.clicks) > 0
    assert development_ads().campaign_insights(**week) == [numbers]
    tomorrow = week["end"] + timedelta(days=1)
    assert ads.campaign_insights(start=tomorrow, end=tomorrow) == []


def test_a_request_without_an_answer_is_confirmed_after_a_restart_too(settings, staff, monkeypatch):
    settings.APP_ENV = "development"
    request = {"request_key": uuid.uuid4(), "name": "Outono fictício", "actor": staff}
    request |= {"objective": "OUTCOME_LEADS", "daily_budget_cents": 1500}
    providers.reset()
    before = providers.ads()
    make = before.create_campaign

    def lose_the_answer(**asked):
        make(**asked)
        raise ProviderUnavailable()

    monkeypatch.setattr(before, "create_campaign", lose_the_answer)
    with pytest.raises(OutcomeUnknown):
        create_ad_campaign(**request)
    refresh_ad_campaigns()  # the page reads its list again, and with it the campaign is kept here
    providers.reset()  # as when the development server starts again

    made = create_ad_campaign(**request)

    after = [campaign.campaign_id for campaign in providers.ads().list_campaigns()]
    providers.reset()
    assert after == [made.campaign_id] == [Campaign.objects.get().external_campaign_id]


def test_a_new_one_can_be_made_whatever_the_local_ones_are_called(settings, campaign):
    settings.APP_ENV = "development"
    Campaign.objects.create(source_system="META", label="À mão", external_campaign_id="c-1")
    draft = CampaignDraft("Outono fictício", "OUTCOME_LEADS", daily_budget_cents=1500)

    ads = development_ads()

    made = ads.create_campaign(draft=draft, request_key=uuid.uuid4(), first_asked_at=timezone.now())

    assert made.campaign_id.isdecimal()
    assert len(ads.list_campaigns()) == 3


@pytest.mark.parametrize(
    ("app_env", "integrations"), [("production", "fake"), ("development", "live")]
)
def test_made_up_providers_exist_only_in_development(settings, app_env, integrations):
    settings.APP_ENV, settings.INTEGRATIONS = app_env, integrations

    for make in (development_ads, development_calendar):
        with pytest.raises(ImproperlyConfigured):
            make()
