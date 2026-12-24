"""Live Marketing API client for the clinic's ad account (RF-28, RF-29).

Like meta_client.py: one fixed HTTPS host, no redirects, and the token only in a header, never
returned or logged (R-SECRETS, R-SECURITY). Creating carries a key with which Meta answers a
repeated request with the first campaign, for some days, and changes set values, so both can be
sent again after a lost answer (R-PROVIDER-WRITES). What it needs is in
docs/engineering/meta-ads.md.
"""

import json
import re
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from time import monotonic
from urllib.parse import urlencode

from .ads import AdAccount, AdCampaign, AdsRejected, AdsThrottled, CampaignInsight, check_key
from .errors import ProviderError, ProviderNotFound, ProviderUnavailable
from .meta_client import (
    GRAPH_HOST,
    GRAPH_VERSION_RE,
    UNSAFE_HEADER_RE,
    MetaAuthorizationRequired,
    MetaNotConfigured,
    _exchange,
)

ID_RE = re.compile(r"[0-9]{1,40}")
WHOLE_RE = re.compile(r"[0-9]{1,15}")
AMOUNT_RE = re.compile(r"[0-9]{1,15}(\.[0-9]{1,10})?")
CAMPAIGN_FIELDS = (
    "id,account_id,name,objective,status,effective_status,daily_budget,lifetime_budget,"
    "created_time,updated_time"
)
NAMES = {"daily_budget_cents": "daily_budget", "lifetime_budget_cents": "lifetime_budget"}
BLAMED = {"name", "objective", "status", "daily_budget", "lifetime_budget"}
PAGE_SIZE, LONGEST_READ = 100, 60  # rows, and seconds for all the pages together

# Meta says to go by these numbers, since its texts change (Marketing API error reference).
THROTTLED = {4, 17, 32, 613, 80000, 80003, 80004}
BUDGET_CHANGED_TOO_OFTEN = 1487632  # comes as throttling, but waiting an hour is up to people
NO_ACCESS = {3, 10, 102, 190, *range(200, 300)}
TEMPORARY = {1, 2, 341}
NOT_THERE = {33, 1487566}  # subcodes: unknown or not visible, and deleted
TOOK_TOO_LONG = 1504018  # subcode of numbers that weren't ready in time
VERSION_EXPIRED = 2635
RUNNING_ACCOUNT = {1, 9}  # active, and in the grace period after a failed payment


class MetaAds:
    """Live AdsProvider for one ad account."""

    def __init__(self, *, access_token: str, account_id: str, version: str):
        self.access_token, self.version = access_token.strip(), version.strip()
        self.account_id = account_id.strip().removeprefix("act_")
        self.account_path = f"act_{self.account_id}"

    def account(self):
        fields = "name,currency,account_status,min_daily_budget"
        row = self._request("GET", self.account_path, query={"fields": fields})
        return _parsed(
            lambda: AdAccount(
                account_id=self.account_id,
                name=_text(row["name"]),
                currency=_text(row["currency"]),
                active=_whole(row["account_status"]) in RUNNING_ACCOUNT,
                min_daily_budget_cents=_whole(row["min_daily_budget"]),
            )
        )

    def list_campaigns(self):
        return [
            _campaign(row)
            for row in self._rows(f"{self.account_path}/campaigns", {"fields": CAMPAIGN_FIELDS})
        ]

    def get_campaign(self, *, campaign_id):
        if not ID_RE.fullmatch(campaign_id):
            raise ProviderNotFound()
        row = self._request("GET", campaign_id, query={"fields": CAMPAIGN_FIELDS})
        if not self._is_ours(row):
            raise ProviderNotFound()  # the token may see other accounts too
        return _campaign(row)

    def _is_ours(self, row: object) -> bool:
        return _parsed(lambda: _id(row["account_id"])) == self.account_id

    def create_campaign(self, *, draft, request_key, first_asked_at):
        check_key(first_asked_at)
        created = self._request(
            "POST",
            f"{self.account_path}/campaigns",
            headers={"X-Client-Idempotent-Key": str(request_key)},
            body={
                "name": draft.name,
                "objective": draft.objective,
                "status": "PAUSED",
                "special_ad_categories": [],
                "daily_budget": draft.daily_budget_cents,
                "bid_strategy": "LOWEST_COST_WITHOUT_CAP",
            },
        )
        return self._read_again(_parsed(lambda: _id(created["id"])))

    def update_campaign(self, *, campaign, changes):
        body = {NAMES.get(name, name): value for name, value in changes.items()}
        if self._request("POST", campaign.campaign_id, body=body).get("success") is not True:
            raise ProviderUnavailable()
        return self._read_again(campaign.campaign_id)

    def _read_again(self, campaign_id: str) -> AdCampaign:
        """After a write that Meta accepted: whatever goes wrong now, it has happened."""
        try:
            return self.get_campaign(campaign_id=campaign_id)
        except ProviderError as error:
            raise ProviderUnavailable() from error

    def campaign_insights(self, *, start, end):
        query = {
            "level": "campaign",
            "fields": "account_id,campaign_id,spend,reach,inline_link_clicks",
            "time_range": json.dumps({"since": start.isoformat(), "until": end.isoformat()}),
        }
        return [_insight(row) for row in self._rows(f"{self.account_path}/insights", query)]

    def _rows(self, path: str, query: dict):
        """Every row, page by page. Part of a list must not look like all of it: with a broken page,
        a row of another account or no end in sight there is no list."""
        after, seen, until = None, set(), monotonic() + LONGEST_READ
        while True:
            start = {"after": after} if after else {}
            answer = self._request("GET", path, query={**query, **start, "limit": PAGE_SIZE})
            rows, after = _parsed(lambda page=answer: _page(page))
            for row in rows:
                if not self._is_ours(row):
                    raise ProviderUnavailable()
                yield row
            if after is None:
                return
            if after in seen or monotonic() > until:
                raise ProviderUnavailable()
            seen.add(after)

    def _request(
        self,
        method: str,
        path: str,
        *,
        query: dict | None = None,
        headers: dict | None = None,
        body: dict | None = None,
    ) -> dict:
        if (
            self.access_token.split() != [self.access_token]  # nothing, or more than one word
            or not self.access_token.isascii()
            or UNSAFE_HEADER_RE.search(self.access_token)
            or not GRAPH_VERSION_RE.match(self.version)
            or not ID_RE.fullmatch(self.account_id)
        ):
            raise MetaNotConfigured()
        # The language of the sentences that Meta writes for people.
        encoded = urlencode({**(query or {}), "locale": "pt_PT"})
        status, raw = _exchange(
            GRAPH_HOST,
            method,
            f"/{self.version}/{path}?{encoded}",
            {
                "Authorization": f"Bearer {self.access_token}",
                "Content-Type": "application/json",
                **(headers or {}),
            },
            None if body is None else json.dumps(body).encode(),
            keep_refusals=True,
        )
        try:
            answer = json.loads(raw) if raw else None
        except (ValueError, RecursionError):
            answer = None
        if not 200 <= status < 300:
            error = answer.get("error") if isinstance(answer, dict) else None
            refusal = _refusal(status, error, self.access_token)
            if isinstance(refusal, ProviderNotFound) and path.startswith(self.account_path):
                raise MetaNotConfigured()  # a wrong account, or one that the token may not see
            raise refusal
        if not isinstance(answer, dict):
            raise ProviderUnavailable()
        return answer


def _refusal(status: int, error: object, secret: str) -> ProviderError:
    error = error if isinstance(error, dict) else {}
    code, subcode = (
        number if type(number) is int else None
        for number in (error.get("code"), error.get("error_subcode"))
    )
    if subcode != BUDGET_CHANGED_TOO_OFTEN and (code in THROTTLED or status == 429):
        return AdsThrottled()
    if code in NO_ACCESS or status == 401 or (status == 403 and code is None):
        return MetaAuthorizationRequired()
    passing = code in TEMPORARY or subcode == TOOK_TOO_LONG or error.get("is_transient") is True
    if passing or not 400 <= status < 500:
        return ProviderUnavailable()
    if subcode in NOT_THERE:
        return ProviderNotFound()
    if code == VERSION_EXPIRED:
        return MetaNotConfigured()
    return AdsRejected(_sentence(error.get("error_user_msg"), secret), field=_blamed(error))


def _sentence(text: object, secret: str) -> str:
    if not isinstance(text, str) or secret in text:
        return ""
    return " ".join(UNSAFE_HEADER_RE.sub(" ", text).split())[:300]


def _blamed(error: dict) -> str | None:
    """The field in `[["daily_budget"]]`. Meta sends the details as an object or as text."""
    details = error.get("error_data")
    try:
        details = json.loads(details) if isinstance(details, str) else details
        ((name,), *_) = details["blame_field_specs"]
    except (KeyError, TypeError, ValueError, RecursionError):
        return None
    return name if isinstance(name, str) and name in BLAMED else None


def _parsed(read):
    """What `read` makes of an answer. One that doesn't have what was asked for is no answer."""
    try:
        return read()
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        raise ProviderUnavailable() from error


def _page(answer: dict) -> tuple[list, str | None]:
    """The rows, and where the next page starts. None after the last one, which says in the same
    way where it ends."""
    rows, paging = answer["data"], answer.get("paging", {})
    cursors = {name: _text(cursor) for name, cursor in paging.get("cursors", {}).items()}
    more, after = _text(paging.get("next", "")), cursors.get("after", "")
    if not isinstance(rows, list) or (more and not after):
        raise ValueError("not a page")
    return rows, after if more else None


def _text(value: object) -> str:
    if not isinstance(value, str):
        raise TypeError("not text")
    return value


def _id(value: object) -> str:
    if not ID_RE.fullmatch(_text(value)):
        raise ValueError("not an id")
    return value


def _whole(value: object) -> int:
    """A count or an amount in cents, which Meta writes as a number or as text."""
    if not WHOLE_RE.fullmatch(str(value)):
        raise ValueError("not a whole number")
    return int(value)


def _budget(value: object) -> int | None:
    """Zero says that the campaign has no budget of that kind."""
    return None if value is None else _whole(value) or None


def _cents(amount: object) -> int:
    if not AMOUNT_RE.fullmatch(_text(amount)):
        raise ValueError("not an amount")
    return int((Decimal(amount) * 100).to_integral_value(ROUND_HALF_UP))


def _campaign(row: object) -> AdCampaign:
    return _parsed(
        lambda: AdCampaign(
            campaign_id=_id(row["id"]),
            name=_text(row["name"]),
            objective=_text(row["objective"]),
            status=_text(row["status"]),
            delivery=_text(row["effective_status"]),
            daily_budget_cents=_budget(row.get("daily_budget")),
            lifetime_budget_cents=_budget(row.get("lifetime_budget")),
            created_at=datetime.strptime(row["created_time"], "%Y-%m-%dT%H:%M:%S%z"),
            updated_at=datetime.strptime(row["updated_time"], "%Y-%m-%dT%H:%M:%S%z"),
        )
    )


def _insight(row: object) -> CampaignInsight:
    return _parsed(
        lambda: CampaignInsight(
            campaign_id=_id(row["campaign_id"]),
            spend_cents=_cents(row["spend"]),
            reach=_whole(row["reach"]),
            clicks=_whole(row.get("inline_link_clicks", 0)),  # left out when there are none
        )
    )
