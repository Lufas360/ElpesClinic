"""The in-memory stand-in for Meta's ad campaigns keeps the rules that the app relies on."""

import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta

import pytest
import time_machine

from apps.integrations import ads as ads_module
from apps.integrations import providers
from apps.integrations.ads import AdsRejected, CampaignDraft, CampaignInsight, FakeAds
from apps.integrations.errors import ProviderNotFound, ProviderUnavailable

NOW = datetime(2026, 9, 24, 9, tzinfo=UTC)
DRAFT = CampaignDraft("Outono fictício", "OUTCOME_LEADS", daily_budget_cents=1500)


@pytest.fixture
def ads():
    return FakeAds()


def create(ads, draft=DRAFT, key=None):
    return ads.create_campaign(draft=draft, request_key=key or uuid.uuid4(), first_asked_at=NOW)


def test_a_campaign_starts_paused_and_the_same_request_makes_only_one(ads):
    key = uuid.uuid4()

    first = create(ads, key=key)

    assert (first.status, first.delivery, first.daily_budget_cents) == ("PAUSED", "PAUSED", 1500)
    assert create(ads, key=key) == first
    assert ads.list_campaigns() == [first]
    other = CampaignDraft("Outra", "OUTCOME_LEADS", daily_budget_cents=1500)
    with pytest.raises(AdsRejected):
        create(ads, other, key=key)
    second = create(ads, other)
    assert ads.list_campaigns() == [first, second]
    week_later = time_machine.travel(NOW + timedelta(days=7), tick=False)
    with week_later, pytest.raises(ProviderUnavailable):
        create(ads, key=key)


@pytest.mark.parametrize(("keys", "made"), [([uuid.uuid4()] * 8, 1), ([None] * 8, 8)])
def test_requests_at_the_same_time_make_one_campaign_each(ads, monkeypatch, keys, made):
    """One stand-in answers all the threads of the development server."""

    class SlowClock(datetime):
        @classmethod
        def now(cls, tz=None):
            time.sleep(0.01)
            return NOW

    monkeypatch.setattr(ads_module, "datetime", SlowClock)
    monkeypatch.setattr(ads, "_check_budget", lambda cents: time.sleep(0.01))

    with ThreadPoolExecutor(len(keys)) as threads:
        answers = list(threads.map(lambda key: create(ads, key=key), keys))

    assert len(ads.list_campaigns()) == made
    assert len({campaign.campaign_id for campaign in answers}) == made


def test_changes_at_the_same_time_are_all_kept(ads, monkeypatch):
    created = create(ads)
    monkeypatch.setattr(ads, "_check_budget", lambda cents: time.sleep(0.02))
    wanted = [{"status": "ACTIVE"}, {"daily_budget_cents": 1900}, {"name": "Outro nome"}]

    with ThreadPoolExecutor(len(wanted)) as threads:
        list(threads.map(lambda some: ads.update_campaign(campaign=created, changes=some), wanted))

    now = ads.get_campaign(campaign_id=created.campaign_id)
    assert (now.status, now.daily_budget_cents, now.name) == ("ACTIVE", 1900, "Outro nome")


def test_whoever_comes_first_at_the_same_time_shares_one_stand_in(monkeypatch):
    """With one each, everybody would lose the campaigns of the others."""

    class SlowToStart(FakeAds):
        def __init__(self):
            time.sleep(0.05)
            super().__init__()

    monkeypatch.setattr(providers, "FakeAds", SlowToStart)
    providers.reset()

    with ThreadPoolExecutor(4) as threads:
        made = list(threads.map(lambda _: create(providers.ads()).campaign_id, range(4)))

    kept = [campaign.campaign_id for campaign in providers.ads().list_campaigns()]
    providers.reset()
    assert sorted(kept) == sorted(made) and len(set(made)) == 4


def test_a_change_leaves_the_rest_and_moves_the_version(ads):
    """As on Meta, the time of the last change doesn't tell about a budget."""
    created = create(ads)
    later = NOW + timedelta(days=1)

    with time_machine.travel(later, tick=False):
        running = ads.update_campaign(campaign=created, changes={"status": "ACTIVE"})
    richer = ads.update_campaign(campaign=created, changes={"daily_budget_cents": 2000})

    assert (running.status, running.delivery, running.updated_at) == ("ACTIVE", "ACTIVE", later)
    assert (running.name, running.daily_budget_cents) == (created.name, 1500)
    assert (richer.daily_budget_cents, richer.updated_at) == (2000, later)
    assert len({created.version, running.version, richer.version}) == 3
    assert ads.get_campaign(campaign_id=created.campaign_id) == richer


def test_a_budget_under_the_minimum_is_refused_with_a_reason(ads):
    created = create(ads)

    for refused in (
        lambda: create(ads, CampaignDraft("Outra", "OUTCOME_LEADS", 99)),
        lambda: ads.update_campaign(campaign=created, changes={"daily_budget_cents": 99}),
    ):
        with pytest.raises(AdsRejected) as caught:
            refused()
        assert caught.value.field == "daily_budget"
        assert "1,00 €" in caught.value.user_message
    assert ads.list_campaigns() == [created]


def test_an_unknown_campaign_is_not_found(ads):
    gone = create(ads)
    ads.campaigns.clear()

    with pytest.raises(ProviderNotFound):
        ads.get_campaign(campaign_id=gone.campaign_id)
    with pytest.raises(ProviderNotFound):
        ads.update_campaign(campaign=gone, changes={"status": "ACTIVE"})


def test_numbers_cover_the_days_asked_for_and_never_add_up_people(ads):
    first, last = date(2026, 9, 1), date(2026, 9, 2)
    ads.add_day(day=first, insight=CampaignInsight("1", spend_cents=1000, reach=90, clicks=4))
    ads.add_day(day=last, insight=CampaignInsight("1", spend_cents=500, reach=60, clicks=1))

    assert ads.campaign_insights(start=first, end=first) == [CampaignInsight("1", 1000, 90, 4)]
    assert ads.campaign_insights(start=first, end=last) == [CampaignInsight("1", 1500, 90, 5)]
    assert ads.campaign_insights(start=date(2026, 9, 3), end=date(2026, 9, 3)) == []
