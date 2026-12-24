"""Ad campaigns on Meta (RF-28, RF-29) behind an interface, with an in-memory stand-in.

Meta keeps the campaigns: name, status, budget and numbers are always read from there, and a change
counts once Meta has confirmed it (R-PROVIDER-WRITES). The live client is in meta_ads.py. Amounts
are in cents of the ad account's currency.
"""

import hashlib
import threading
import uuid
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from typing import Protocol, TypedDict

from .errors import ProviderNotFound, ProviderRejected, ProviderUnavailable

KEY_LASTS = timedelta(days=6)  # Meta forgets the key of a request seven days after its first use


class AdsRejected(ProviderRejected):
    """Meta refused a value. `user_message` is the sentence Meta wrote for people, if there is one,
    and `field` the value it blames, by Meta's name. Neither belongs in the audit."""

    code = "ads_rejected"

    def __init__(self, user_message: str = "", *, field: str | None = None):
        super().__init__(self.code)
        self.user_message, self.field = user_message, field


class AdsThrottled(ProviderUnavailable):
    """Too many requests for now, so nothing was done."""

    code = "ads_throttled"

    def __init__(self):
        super().__init__(self.code, dispatched=False)


@dataclass(frozen=True)
class AdAccount:
    account_id: str
    name: str
    currency: str
    active: bool
    min_daily_budget_cents: int


@dataclass(frozen=True)
class AdCampaign:
    """`status` is what people chose, ACTIVE or PAUSED, and `delivery` what Meta makes of it, like
    IN_PROCESS or WITH_ISSUES. Without a budget here, the ad sets have their own."""

    campaign_id: str
    name: str
    objective: str
    status: str
    delivery: str
    daily_budget_cents: int | None
    lifetime_budget_cents: int | None
    created_at: datetime
    updated_at: datetime

    @property
    def version(self) -> str:
        """What a page saw, to notice that someone changed it since, in Ads Manager too. Meta's own
        `updated_at` stays the same when only a budget changes."""
        seen = (self.name, self.status, self.daily_budget_cents, self.lifetime_budget_cents)
        return hashlib.sha256(repr(seen).encode()).hexdigest()[:16]


@dataclass(frozen=True)
class CampaignDraft:
    name: str
    objective: str
    daily_budget_cents: int


class CampaignChanges(TypedDict, total=False):
    name: str
    status: str
    daily_budget_cents: int
    lifetime_budget_cents: int


@dataclass(frozen=True)
class CampaignInsight:
    """Meta's numbers for one campaign over some days, by the ad account's clock. `reach` counts
    people, so it can't be added up over days or campaigns. `clicks` are those on the ad's link."""

    campaign_id: str
    spend_cents: int
    reach: int
    clicks: int


class AdsProvider(Protocol):
    def account(self) -> AdAccount: ...

    def list_campaigns(self) -> list[AdCampaign]:
        """All but the archived and deleted ones."""

    def get_campaign(self, *, campaign_id: str) -> AdCampaign: ...

    def create_campaign(
        self, *, draft: CampaignDraft, request_key: uuid.UUID, first_asked_at: datetime
    ) -> AdCampaign:
        """Always paused. The same key and draft again return the first campaign, as long as Meta
        knows the key. The caller keeps when it was first used: see `check_key`."""

    def update_campaign(self, *, campaign: AdCampaign, changes: CampaignChanges) -> AdCampaign:
        """`campaign` as `get_campaign` has just returned it, which makes sure that it is one of
        the clinic's. Only the changes are sent."""

    def campaign_insights(self, *, start: date, end: date) -> list[CampaignInsight]:
        """Both days included. A campaign that wasn't shown to anyone is not in the list."""


def check_key(first_asked_at: datetime) -> None:
    """Once Meta has forgotten a key, the same request would make a second campaign. So an old one
    isn't sent again, and whether the first was made stays unknown."""
    if datetime.now(UTC) - first_asked_at > KEY_LASTS:
        raise ProviderUnavailable()


class FakeAds:
    """In-memory AdsProvider that keeps Meta's rules. `add_day` records one campaign's numbers for
    one day."""

    def __init__(self):
        self.one_at_a_time = threading.Lock()  # the development server answers in threads
        self.campaigns: dict[str, AdCampaign] = {}
        self.drafts: dict[str, CampaignDraft] = {}
        self.days: dict[tuple[str, date], CampaignInsight] = {}

    def account(self):
        return AdAccount("9001", "Clínica fictícia", "EUR", True, min_daily_budget_cents=100)

    def list_campaigns(self):
        return list(self.campaigns.values())

    def get_campaign(self, *, campaign_id):
        if campaign_id not in self.campaigns:
            raise ProviderNotFound()
        return self.campaigns[campaign_id]

    def create_campaign(self, *, draft, request_key, first_asked_at):
        check_key(first_asked_at)
        # The same key gives the same campaign, also after the development server started again.
        campaign_id = str(120_210_000_000_000_000 + request_key.int % 10**15)
        with self.one_at_a_time:
            if campaign_id in self.campaigns:
                if self.drafts.get(campaign_id, draft) != draft:
                    raise AdsRejected()
                return self.campaigns[campaign_id]
            self._check_budget(draft.daily_budget_cents)
            now = datetime.now(UTC)
            self.campaigns[campaign_id] = AdCampaign(
                campaign_id=campaign_id,
                name=draft.name,
                objective=draft.objective,
                status="PAUSED",
                delivery="PAUSED",
                daily_budget_cents=draft.daily_budget_cents,
                lifetime_budget_cents=None,
                created_at=now,
                updated_at=now,
            )
            self.drafts[campaign_id] = draft
            return self.campaigns[campaign_id]

    def update_campaign(self, *, campaign, changes):
        with self.one_at_a_time:
            now = self.get_campaign(campaign_id=campaign.campaign_id)
            self._check_budget(changes.get("daily_budget_cents"))
            changed = replace(now, **changes)
            if (changed.name, changed.status) != (now.name, now.status):
                changed = replace(changed, delivery=changed.status, updated_at=datetime.now(UTC))
            self.campaigns[now.campaign_id] = changed
            return changed

    def _check_budget(self, cents):
        if cents is not None and cents < self.account().min_daily_budget_cents:
            raise AdsRejected("O orçamento diário mínimo é de 1,00 €.", field="daily_budget")

    def add_day(self, *, day: date, insight: CampaignInsight) -> None:
        self.days[(insight.campaign_id, day)] = insight

    def campaign_insights(self, *, start, end):
        numbers: dict[str, list[CampaignInsight]] = {}
        for (campaign_id, day), insight in self.days.items():
            if start <= day <= end:
                numbers.setdefault(campaign_id, []).append(insight)
        return [
            CampaignInsight(
                campaign_id,
                spend_cents=sum(day.spend_cents for day in days),
                reach=max(day.reach for day in days),  # at least: the same people come back
                clicks=sum(day.clicks for day in days),
            )
            for campaign_id, days in numbers.items()
        ]
