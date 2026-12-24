"""The live Marketing API client (RF-28, RF-29) against answers in Meta's documented shape. No
network and no real data."""

import itertools
import json
import uuid
from datetime import UTC, date, datetime, timedelta
from urllib.parse import parse_qs, urlsplit

import pytest
import time_machine

from apps.integrations import meta_ads, providers
from apps.integrations.ads import (
    AdAccount,
    AdCampaign,
    AdsRejected,
    AdsThrottled,
    CampaignDraft,
    CampaignInsight,
)
from apps.integrations.errors import ProviderNotFound, ProviderUnavailable
from apps.integrations.meta_client import MetaAuthorizationRequired, MetaNotConfigured

CAMPAIGN = {
    "id": "120210000000000001",
    "account_id": "9001",
    "name": "Verão fictício",
    "objective": "OUTCOME_LEADS",
    "status": "PAUSED",
    "effective_status": "PAUSED",
    "daily_budget": "1500",
    "lifetime_budget": "0",
    "created_time": "2026-09-20T10:00:00+0100",
    "updated_time": "2026-09-24T09:30:00+0100",
}
READ = AdCampaign(
    campaign_id="120210000000000001",
    name="Verão fictício",
    objective="OUTCOME_LEADS",
    status="PAUSED",
    delivery="PAUSED",
    daily_budget_cents=1500,
    lifetime_budget_cents=None,
    created_at=datetime(2026, 9, 20, 9, tzinfo=UTC),
    updated_at=datetime(2026, 9, 24, 8, 30, tzinfo=UTC),
)
NOW = datetime(2026, 9, 24, 9, tzinfo=UTC)
NEW = {
    "draft": CampaignDraft("Verão fictício", "OUTCOME_LEADS", daily_budget_cents=1500),
    "request_key": uuid.UUID("00000000-0000-4000-8000-000000000001"),
    "first_asked_at": NOW,
}
TOO_LOW = "O orçamento é demasiado baixo."


def page(row, *, after="next", more=True):
    paging = {"cursors": {"before": "x", "after": after}, **({"next": "https://…"} if more else {})}
    return 200, {"data": [row], "paging": paging}


def refusal(status=400, **error):
    return status, {"error": {"message": "(#100) internal text", "type": "OAuthException", **error}}


@pytest.fixture
def ads(monkeypatch):
    """A client whose answers come from `ads.answers`; what it sent is in `ads.calls`."""

    def exchange(host, method, path, headers, body, *, keep_refusals=False):
        url = urlsplit(path)
        client.calls.append(
            {
                "host": host,
                "method": method,
                "path": url.path,
                "query": {name: values[0] for name, values in parse_qs(url.query).items()},
                "headers": headers,
                "body": json.loads(body) if body else None,
            }
        )
        assert keep_refusals  # their numbers say what to do
        answer = client.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        status, content = answer
        if content is None or isinstance(content, bytes):
            return status, content
        return status, json.dumps(content).encode()

    monkeypatch.setattr(meta_ads, "_exchange", exchange)
    client = meta_ads.MetaAds(
        access_token="fictional-token", account_id="act_9001", version="v27.0"
    )
    client.answers, client.calls = [], []
    return client


def test_campaigns_are_read_page_by_page(ads):
    second = {
        **CAMPAIGN,
        "id": "120210000000000002",
        "daily_budget": None,
        "lifetime_budget": "9000",
    }
    ads.answers = [
        (200, {"data": [CAMPAIGN], "paging": {"cursors": {"after": "next"}, "next": "https://…"}}),
        (200, {"data": [second], "paging": {"cursors": {"after": "end"}}}),
    ]

    first, other = ads.list_campaigns()

    assert first == READ
    assert (other.daily_budget_cents, other.lifetime_budget_cents) == (None, 9000)
    one, two = ads.calls
    assert (one["host"], one["method"]) == ("graph.facebook.com", "GET")
    assert one["path"] == two["path"] == "/v27.0/act_9001/campaigns"
    assert one["headers"]["Authorization"] == "Bearer fictional-token"
    assert "fictional-token" not in json.dumps([one["path"], one["query"]])
    assert "after" not in one["query"] and two["query"]["after"] == "next"
    assert one["query"]["fields"] == two["query"]["fields"]


def test_a_long_list_is_read_to_its_end(ads):
    campaigns = [{**CAMPAIGN, "id": str(number)} for number in range(1, 22)]
    ads.answers = [page(campaign, after=campaign["id"]) for campaign in campaigns[:-1]]
    ads.answers.append(page(campaigns[-1], after="21", more=False))

    read = ads.list_campaigns()

    assert [campaign.campaign_id for campaign in read] == [str(n) for n in range(1, 22)]
    assert len(ads.calls) == 21


def test_a_campaign_is_created_paused_with_a_key_that_makes_repeating_safe(ads):
    ads.answers = [(200, {"id": CAMPAIGN["id"]}), (200, CAMPAIGN)]

    assert ads.create_campaign(**NEW) == READ

    create, read = ads.calls
    assert (create["method"], create["path"]) == ("POST", "/v27.0/act_9001/campaigns")
    assert create["headers"]["X-Client-Idempotent-Key"] == str(NEW["request_key"])
    assert create["body"] == {
        "name": "Verão fictício",
        "objective": "OUTCOME_LEADS",
        "status": "PAUSED",
        "special_ad_categories": [],
        "daily_budget": 1500,
        "bid_strategy": "LOWEST_COST_WITHOUT_CAP",
    }
    assert create["query"]["locale"] == "pt_PT"  # Meta explains a refusal in this language
    assert (read["method"], read["path"]) == ("GET", f"/v27.0/{CAMPAIGN['id']}")


def test_a_lost_answer_is_asked_for_again_only_while_meta_knows_the_key(ads):
    """Meta forgets a key after seven days, and would then make a second campaign."""
    ads.answers = [ProviderUnavailable(), (200, {"id": CAMPAIGN["id"]}), (200, CAMPAIGN)]
    with pytest.raises(ProviderUnavailable):
        ads.create_campaign(**NEW)

    with time_machine.travel(NOW + timedelta(days=5), tick=False):
        assert ads.create_campaign(**NEW) == READ
    first, again, _ = ads.calls
    assert first == again

    too_late = time_machine.travel(NOW + timedelta(days=6, seconds=1), tick=False)
    with too_late, pytest.raises(ProviderUnavailable) as caught:
        ads.create_campaign(**NEW)
    assert type(caught.value) is ProviderUnavailable and caught.value.dispatched
    assert len(ads.calls) == 3


@pytest.mark.parametrize(
    ("changes", "sent"),
    [
        ({"status": "ACTIVE"}, {"status": "ACTIVE"}),
        ({"name": "Outro", "daily_budget_cents": 2000}, {"name": "Outro", "daily_budget": 2000}),
        ({"lifetime_budget_cents": 90000}, {"lifetime_budget": 90000}),
    ],
)
def test_only_what_changed_is_sent_and_the_result_is_read_again(ads, changes, sent):
    running = {**CAMPAIGN, "status": "ACTIVE"}
    ads.answers = [(200, {"success": True}), (200, running)]

    changed = ads.update_campaign(campaign=READ, changes=changes)

    assert changed.status == "ACTIVE"  # what Meta has now, not what was asked for
    write, read = ads.calls
    assert (write["method"], write["path"]) == ("POST", f"/v27.0/{CAMPAIGN['id']}")
    assert write["body"] == sent
    assert (read["method"], read["path"]) == ("GET", write["path"])


def test_a_campaign_of_another_account_cannot_be_read_and_so_not_changed(ads):
    """The clinic's token may see more than one account. A change needs the campaign as read."""
    ads.answers = [(200, {**CAMPAIGN, "account_id": "9002"})]

    with pytest.raises(ProviderNotFound):
        ads.get_campaign(campaign_id=CAMPAIGN["id"])
    assert "account_id" in ads.calls[0]["query"]["fields"].split(",")


@pytest.mark.parametrize("whose", [{"account_id": "9002"}, {"account_id": None}, {}])
def test_rows_of_another_account_fail_the_whole_list(ads, whose):
    unnamed = {name: value for name, value in CAMPAIGN.items() if name != "account_id"}
    ads.answers = [page(CAMPAIGN), page({**unnamed, **whose}, more=False)]
    with pytest.raises(ProviderUnavailable):
        ads.list_campaigns()

    row = {"campaign_id": "1", "spend": "1.00", "reach": "1", **whose}
    ads.answers = [page(row, more=False)]
    with pytest.raises(ProviderUnavailable):
        ads.campaign_insights(start=date(2026, 9, 1), end=date(2026, 9, 30))


def test_the_account_says_its_currency_and_smallest_budget(ads):
    answer = {
        "id": "act_9001",
        "name": "Clínica fictícia",
        "currency": "EUR",
        "account_status": 1,
        "min_daily_budget": 100,
    }
    ads.answers = [(200, answer), (200, {**answer, "account_status": 2})]

    assert ads.account() == AdAccount("9001", "Clínica fictícia", "EUR", True, 100)
    assert not ads.account().active
    assert ads.calls[0]["path"] == "/v27.0/act_9001"


def test_insights_keep_cents_exact(ads):
    row = {"account_id": "9001", "campaign_id": "1", "spend": "1234.35", "reach": "1200"}
    row["inline_link_clicks"] = "34"
    unclicked = {**row, "campaign_id": "2", "spend": "0.29", "reach": "7"}
    del unclicked["inline_link_clicks"]  # Meta leaves out zeros
    ads.answers = [(200, {"data": [row, unclicked], "paging": {"cursors": {"after": "end"}}})]

    assert ads.campaign_insights(start=date(2026, 9, 1), end=date(2026, 9, 30)) == [
        CampaignInsight("1", spend_cents=123435, reach=1200, clicks=34),
        CampaignInsight("2", spend_cents=29, reach=7, clicks=0),
    ]
    (call,) = ads.calls
    assert call["path"] == "/v27.0/act_9001/insights"
    assert call["query"]["level"] == "campaign"
    assert json.loads(call["query"]["time_range"]) == {"since": "2026-09-01", "until": "2026-09-30"}


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        (refusal(code=190), MetaAuthorizationRequired),
        (refusal(403, code=200), MetaAuthorizationRequired),
        (refusal(code=10), MetaAuthorizationRequired),
        ((401, None), MetaAuthorizationRequired),
        ((403, None), MetaAuthorizationRequired),
        (refusal(code=17), AdsThrottled),
        (refusal(code=80004), AdsThrottled),
        (refusal(403, code=4), AdsThrottled),
        ((429, None), AdsThrottled),
        (refusal(code=613, error_subcode=1487632), AdsRejected),
        (refusal(code=2, is_transient=True), ProviderUnavailable),
        (refusal(code=100, is_transient=True), ProviderUnavailable),
        (refusal(code=1), ProviderUnavailable),
        (refusal(code=100, error_subcode=1504018), ProviderUnavailable),
        (refusal(code=100, error_subcode=33), ProviderNotFound),
        (refusal(code=100, error_subcode=1487566), ProviderNotFound),
        (refusal(code=2635), MetaNotConfigured),
        (refusal(code=100), AdsRejected),
        ((400, b"oops"), AdsRejected),
        # Without a number that can be read, the status alone says what happened.
        *(
            ((status, {"error": {field: odd}}), expected)
            for field in ("code", "error_subcode")
            for odd in ([], {}, "190", True)
            for status, expected in (
                (400, AdsRejected),
                (401, MetaAuthorizationRequired),
                (429, AdsThrottled),
                (500, ProviderUnavailable),
            )
        ),
        ((302, None), ProviderUnavailable),
        ((500, b"oops"), ProviderUnavailable),
        ((200, b"not json"), ProviderUnavailable),
        ((200, {"success": False}), ProviderUnavailable),
        ((200, []), ProviderUnavailable),
    ],
)
def test_each_refusal_says_what_staff_can_do_about_it(ads, answer, expected):
    ads.answers = [answer]

    with pytest.raises(expected) as caught:
        ads.update_campaign(campaign=READ, changes={"status": "ACTIVE"})
    assert type(caught.value) is expected
    assert "internal text" not in str(caught.value)


@pytest.mark.parametrize(
    "then", [refusal(code=17), refusal(code=190), ProviderUnavailable(dispatched=False)]
)
@pytest.mark.parametrize("write", ["create", "change"])
def test_what_meta_accepted_has_happened_even_if_it_cannot_be_read_now(ads, write, then):
    """Otherwise staff would be told that nothing was done, and do it a second time."""
    ads.answers = [(200, {"id": CAMPAIGN["id"], "success": True}), then]

    with pytest.raises(ProviderUnavailable) as caught:
        if write == "create":
            ads.create_campaign(**NEW)
        else:
            ads.update_campaign(campaign=READ, changes={"status": "ACTIVE"})
    assert type(caught.value) is ProviderUnavailable and caught.value.dispatched


@pytest.mark.parametrize(
    "ask",
    [
        lambda ads: ads.account(),
        lambda ads: ads.list_campaigns(),
        lambda ads: ads.create_campaign(**NEW),
        lambda ads: ads.campaign_insights(start=date(2026, 9, 1), end=date(2026, 9, 30)),
    ],
)
def test_an_account_that_the_token_cannot_see_is_not_set_up(ads, ask):
    """Its number is wrong, or somebody took the access away: no campaign is gone."""
    ads.answers = [refusal(code=100, error_subcode=33)]

    with pytest.raises(MetaNotConfigured):
        ask(ads)


def test_a_throttled_request_was_never_carried_out(ads):
    ads.answers = [refusal(code=17)]

    with pytest.raises(AdsThrottled) as caught:
        ads.list_campaigns()
    assert not caught.value.dispatched


@pytest.mark.parametrize(
    ("details", "field"),
    [
        ({"blame_field_specs": [["daily_budget"]]}, "daily_budget"),
        ('{"blame_field_specs": [["name"], ["status"]]}', "name"),  # Meta sends text as well
        ({"blame_field_specs": [["targeting", "geo"]]}, None),
        ({"blame_field_specs": [["access_token"]]}, None),
        ({"blame_field_specs": [[["name"]]]}, None),
        ({"blame_field_specs": []}, None),
        ({"blame_field_specs": "odd"}, None),
        ({}, None),
        ("odd", None),
        (None, None),
    ],
)
def test_what_meta_says_to_people_reaches_them_with_the_field(ads, details, field):
    said = TOO_LOW + "\x00\n " + "x" * 400
    ads.answers = [refusal(code=100, error_user_msg=said, error_data=details)]

    with pytest.raises(AdsRejected) as caught:
        ads.create_campaign(**NEW)
    assert caught.value.field == field
    assert caught.value.user_message.startswith(TOO_LOW + " x")
    assert len(caught.value.user_message) == 300


# Not a sentence, or one that gives the token away.
@pytest.mark.parametrize("said", [None, 5, ["x"], "x" * 290 + " fictional-token"])
def test_without_a_sentence_for_people_there_is_none(ads, said):
    ads.answers = [refusal(code=100, error_user_msg=said)]

    with pytest.raises(AdsRejected) as caught:
        ads.get_campaign(campaign_id=CAMPAIGN["id"])
    assert (caught.value.user_message, caught.value.field) == ("", None)


def test_a_list_that_never_ends_is_not_shown_as_complete(ads, monkeypatch):
    ads.answers = [page(CAMPAIGN, after=after) for after in ("one", "two", "one", "two")]
    with pytest.raises(ProviderUnavailable):
        ads.list_campaigns()
    assert len(ads.calls) == 3  # it goes round in circles

    ads.calls.clear()
    ads.answers = [page(CAMPAIGN, after=str(number)) for number in range(100)]
    monkeypatch.setattr(meta_ads, "monotonic", itertools.count(step=5).__next__)
    with pytest.raises(ProviderUnavailable):
        ads.list_campaigns()
    assert 5 < len(ads.calls) < 50  # it takes too long


@pytest.mark.parametrize(
    "broken",
    [
        {"data": None},
        {"data": [None]},
        {"data": [{"id": "1"}]},
        {"data": [CAMPAIGN], "paging": None},
        {"data": [CAMPAIGN], "paging": []},
        {"data": [], "paging": {"next": "https://…"}},
        {"data": [], "paging": {"next": "https://…", "cursors": None}},
        {"data": [], "paging": {"next": "https://…", "cursors": {"after": None}}},
        {"data": [], "paging": {"next": "https://…", "cursors": {"after": ""}}},
        {"data": [], "paging": {"next": None, "cursors": {"after": "x"}}},
        # The last page has to make sense too.
        {"data": [CAMPAIGN], "paging": {"cursors": []}},
        {"data": [CAMPAIGN], "paging": {"cursors": None}},
        {"data": [CAMPAIGN], "paging": {"cursors": {"after": 5}}},
        {"data": [CAMPAIGN], "paging": {"cursors": {"before": [], "after": "end"}}},
        *(
            {"data": [CAMPAIGN, {**CAMPAIGN, field: value}]}
            for field, value in (
                ("id", None),
                ("id", 12),
                ("id", "c-1"),
                ("name", None),
                ("objective", None),
                ("status", None),
                ("effective_status", 1),
                # An amount that isn't a whole number of cents is no amount.
                *(("daily_budget", odd) for odd in ([], "", 1500.9, "1500.9", "-1", True, "１")),
                ("lifetime_budget", {}),
            )
        ),
    ],
)
def test_a_broken_page_is_not_the_end_of_the_list(ads, broken):
    ads.answers = [page(CAMPAIGN), (200, broken), (200, {"data": []})]

    with pytest.raises(ProviderUnavailable):
        ads.list_campaigns()
    assert len(ads.calls) == 2


@pytest.mark.parametrize(
    "broken",
    [
        *({field: None} for field in ("name", "currency", "account_status", "min_daily_budget")),
        {"account_status": 1.9},
        {"min_daily_budget": 99.5},
    ],
)
def test_a_broken_account_is_not_shown(ads, broken):
    account = {"name": "X", "currency": "EUR", "account_status": 1, "min_daily_budget": 100}
    ads.answers = [(200, {**account, **broken})]

    with pytest.raises(ProviderUnavailable):
        ads.account()


@pytest.mark.parametrize(
    "broken",
    [
        *({"spend": odd} for odd in ("", "NaN", "Infinity", "1E9", "-1", "many", 1.5, [], None)),
        *({"reach": odd} for odd in ("", 1.5, "1.5", [], None)),
        *({"inline_link_clicks": odd} for odd in ("", 1.5, [], False)),
        {"campaign_id": None},
    ],
)
def test_broken_numbers_are_not_shown(ads, broken):
    row = {"account_id": "9001", "campaign_id": "1", "spend": "1.00", "reach": "1"}
    ads.answers = [(200, {"data": [{**row, **broken}]})]

    with pytest.raises(ProviderUnavailable):
        ads.campaign_insights(start=date(2026, 9, 1), end=date(2026, 9, 30))


@pytest.mark.parametrize("broken", [{"id": "abc"}, {"id": None}, {"id": 12}, {}])
def test_a_new_campaign_without_a_number_is_not_a_success(ads, broken):
    ads.answers = [(200, broken)]

    with pytest.raises(ProviderUnavailable):
        ads.create_campaign(**NEW)


@pytest.mark.parametrize(
    "broken", [{"updated_time": "yesterday"}, {"daily_budget": "much"}, {"account_id": None}]
)
def test_a_campaign_that_cannot_be_read_is_not_shown(ads, broken):
    ads.answers = [(200, {**CAMPAIGN, **broken})]

    with pytest.raises(ProviderUnavailable):
        ads.get_campaign(campaign_id=CAMPAIGN["id"])


@pytest.mark.parametrize("campaign_id", ["", "me", "1/../me", "12?fields=x", "12\n", "１２"])
def test_an_odd_campaign_id_never_leaves_the_server(ads, campaign_id):
    with pytest.raises(ProviderNotFound):
        ads.get_campaign(campaign_id=campaign_id)
    assert ads.calls == []


@pytest.mark.parametrize(
    "missing",
    [
        {"access_token": ""},
        {"access_token": "a\nb"},
        {"access_token": "two words"},
        {"access_token": "ção"},
        {"account_id": ""},
        {"account_id": "act_../me"},
        {"version": "27"},
    ],
)
def test_without_a_complete_configuration_nothing_is_sent(ads, missing):
    settings = {"access_token": "fictional-token", "account_id": "9001", "version": "v27.0"}
    client = meta_ads.MetaAds(**{**settings, **missing})

    with pytest.raises(MetaNotConfigured):
        client.list_campaigns()
    assert ads.calls == []


def test_the_live_registry_uses_the_ads_settings(settings):
    settings.INTEGRATIONS = "live"
    settings.MARKETING_API_TOKEN = "fictional-token"
    settings.META_AD_ACCOUNT_ID = "9001"
    settings.MARKETING_API_VERSION = "v27.0"
    providers.reset()

    client = providers.ads()

    providers.reset()
    assert isinstance(client, meta_ads.MetaAds)
    assert client.access_token == "fictional-token"
    assert (client.account_path, client.version) == ("act_9001", "v27.0")
