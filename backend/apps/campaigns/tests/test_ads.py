"""Ad campaigns on Meta: reading and changing them (RF-28), and their numbers (RF-29). Fictional
records only."""

import itertools
import json
import uuid
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import pytest
import time_machine

from apps.campaigns.models import AdCampaignRequest, Campaign, LeadSubmission
from apps.campaigns.selectors import campaign_summary
from apps.campaigns.services import _follow, change_ad_campaign, create_ad_campaign, submit_lead
from apps.contacts.models import DuplicateCandidate
from apps.contacts.selectors import get_duplicate
from apps.contacts.services import create_contact, resolve_duplicate
from apps.core.errors import OutcomeUnknown
from apps.core.models import AuditEvent
from apps.core.tests.races import finish, in_thread, is_blocked
from apps.integrations import meta_ads, providers
from apps.integrations.ads import (
    AdsRejected,
    AdsThrottled,
    CampaignDraft,
    CampaignInsight,
    FakeAds,
    check_key,
)
from apps.integrations.errors import ProviderNotFound, ProviderUnavailable
from apps.integrations.meta_client import MetaAuthorizationRequired, MetaNotConfigured

pytestmark = pytest.mark.django_db
URL = "/api/v1/campaigns/ads"
NOW = datetime(2026, 9, 24, 9, tzinfo=UTC)
_numbers = itertools.count(100)


class Ads(FakeAds):
    """Counts what is sent, and can lose an answer or fail."""

    def __init__(self):
        super().__init__()
        self.writes, self.fails, self.loses_answers = [], {}, False

    def _fail(self, method):
        if method in self.fails:
            raise self.fails[method]

    def account(self):
        self._fail("read")
        return super().account()

    def get_campaign(self, *, campaign_id):
        self._fail("read")
        return super().get_campaign(campaign_id=campaign_id)

    def campaign_insights(self, *, start, end):
        self._fail("numbers")
        return super().campaign_insights(start=start, end=end)

    def _write(self, sent, write):
        self._fail("write")
        self.writes.append(sent)
        done = write()
        if self.loses_answers:
            raise ProviderUnavailable()
        return done

    def create_campaign(self, *, draft, request_key, first_asked_at):
        check_key(first_asked_at)
        request = {"draft": draft, "request_key": request_key, "first_asked_at": first_asked_at}
        create = super().create_campaign
        return self._write(draft, lambda: create(**request))

    def update_campaign(self, *, campaign, changes):
        change = super().update_campaign
        return self._write(dict(changes), lambda: change(campaign=campaign, changes=changes))


@pytest.fixture(autouse=True)
def meta(monkeypatch):
    ads = Ads()
    monkeypatch.setattr(providers, "ads", lambda: ads)
    return ads


@pytest.fixture
def running(meta):
    """A campaign made in Ads Manager, which the app hasn't seen yet."""
    return in_ads_manager(meta, name="Verão fictício", status="ACTIVE")


def in_ads_manager(meta, *, name, budget=1500, **changes):
    draft = CampaignDraft(name=name, objective="OUTCOME_LEADS", daily_budget_cents=budget)
    made = FakeAds.create_campaign(
        meta, draft=draft, request_key=uuid.uuid4(), first_asked_at=datetime.now(UTC)
    )
    if changes:
        made = FakeAds.update_campaign(meta, campaign=made, changes=changes)
    return made


def new(**overrides):
    body = {"id": str(uuid.uuid4()), "name": "Outono fictício", "objective": "OUTCOME_LEADS"}
    return {**body, "daily_budget_cents": 1000, **overrides}


def create(client, body):
    return client.post(URL, body, content_type="application/json")


def change(client, campaign, **changes):
    body = {"version": campaign.version, **changes}
    return client.patch(f"{URL}/{campaign.campaign_id}", body, content_type="application/json")


def error(response):
    return response.json()["error"]


# Reading


def test_the_list_is_what_meta_has_now(staff_client, meta, running):
    with time_machine.travel(NOW + timedelta(hours=1), tick=False):
        in_ads_manager(meta, name="Outono fictício")

    body = staff_client.get(URL).json()

    assert body["account"] == {
        "account_id": "9001",
        "name": "Clínica fictícia",
        "currency": "EUR",
        "active": True,
        "min_daily_budget_cents": 100,
    }
    newest, first = body["campaigns"]
    assert (newest["name"], newest["status"]) == ("Outono fictício", "PAUSED")
    assert first == {
        "external_campaign_id": running.campaign_id,
        "name": "Verão fictício",
        "objective": "OUTCOME_LEADS",
        "status": "ACTIVE",
        "delivery": "ACTIVE",
        "daily_budget_cents": 1500,
        "lifetime_budget_cents": None,
        "created_at": "2026-09-24T10:00:00+01:00",
        "version": running.version,
    }


def test_the_app_keeps_a_campaign_for_each_one_and_follows_meta(staff_client, meta, running):
    other = Campaign.objects.create(source_system="META", utm_campaign="antiga", label="Antiga")
    long_name = in_ads_manager(meta, name="N" * 250)
    staff_client.get(URL)
    rows = Campaign.objects.exclude(external_campaign_id=None)
    kept = rows.get(external_campaign_id=running.campaign_id)
    assert (kept.source_system, kept.label, kept.is_active) == ("META", "Verão fictício", True)
    paused = rows.get(external_campaign_id=long_name.campaign_id)
    assert (paused.label, paused.is_active) == ("N" * 200, False)

    with time_machine.travel(NOW + timedelta(minutes=1), tick=False):
        renamed = {"name": "Verão renomeado", "status": "PAUSED"}
        FakeAds.update_campaign(meta, campaign=running, changes=renamed)
        staff_client.get(URL)
    again = rows.get(external_campaign_id=running.campaign_id)
    assert (again.pk, again.label, again.is_active) == (kept.pk, "Verão renomeado", False)

    with time_machine.travel(NOW + timedelta(minutes=2), tick=False):
        FakeAds.update_campaign(meta, campaign=running, changes={"status": "ACTIVE"})
        staff_client.get(URL)
        assert rows.get(pk=kept.pk).is_active
    with time_machine.travel(NOW + timedelta(minutes=3), tick=False):
        del meta.campaigns[running.campaign_id]  # archived
        staff_client.get(URL)
    assert not rows.get(pk=kept.pk).is_active
    other.refresh_from_db()
    assert other.is_active and rows.count() == 2


def test_a_list_read_before_a_change_does_not_undo_it(staff_client, meta, running):
    staff_client.get(URL)
    old = FakeAds.list_campaigns(meta)

    def changed_meanwhile():
        with time_machine.travel(NOW + timedelta(seconds=1), tick=False):
            change(staff_client, running, name="Nome novo")
        return old

    meta.list_campaigns = changed_meanwhile
    (late,) = staff_client.get(URL).json()["campaigns"]

    assert Campaign.objects.get().label == "Nome novo"
    # Nor can the page that got it: it's told that the campaign changed.
    assert late["version"] == running.version
    assert change(staff_client, running, daily_budget_cents=2500).status_code == 409


def test_leads_of_an_ad_that_the_app_did_not_know_are_its_own(staff_client, running):
    """Someone made the campaign in Ads Manager, and people came before anyone opened the page."""
    came, other = lead(utm_campaign=running.campaign_id), lead(utm_campaign="desconhecida")
    copied = lead(utm_campaign=running.campaign_id, utm_source="newsletter")
    assert (came.campaign, other.campaign, copied.campaign) == (None, None, None)

    staff_client.get(URL)

    campaign = Campaign.objects.get()
    for contact in (came, other, copied):
        contact.refresh_from_db()
    assert (came.campaign, other.campaign, copied.campaign) == (campaign, None, None)
    request = LeadSubmission.objects.get(campaign=campaign)
    assert request.contact == came
    trail = AuditEvent.objects.filter(action="UPDATE")
    assert {row.entity_id for row in trail} == {request.pk, came.pk}
    for row in trail:
        assert (row.actor, row.changes) == (None, {"campaign": [None, str(campaign.pk)]})
    today = {"start": date(2026, 9, 24), "end": date(2026, 9, 24)}
    leads = {(row["source"], row["label"]): row["leads"] for row in campaign_summary(**today)}
    assert leads == {("LANDING_PAGE", "Verão fictício"): 1, ("LANDING_PAGE", "Sem campanha"): 2}


def test_so_are_those_whose_link_has_the_name_that_its_campaign_got_later(staff_client, running):
    came = lead(utm_source="Instagram", utm_campaign="verao-ads")
    staff_client.get(URL)
    Campaign.objects.update(utm_campaign="verao-ads")

    staff_client.get(URL)

    came.refresh_from_db()
    assert came.campaign == Campaign.objects.get()


def test_a_campaign_of_our_page_keeps_its_leads_and_gets_no_earlier_ones(staff_client, running):
    lead(utm_campaign="outono")
    staff_client.get(URL)
    Campaign.objects.update(utm_campaign="verao-ads")
    for name in ("verao-ads", "outono"):
        Campaign.objects.create(source_system="LANDING_PAGE", utm_campaign=name, label="Site")
    kept = lead(utm_campaign="verao-ads")

    staff_client.get(URL)

    on_the_page = LeadSubmission.objects.filter(campaign__source_system="LANDING_PAGE")
    assert [submission.contact for submission in on_the_page] == [kept]


def test_a_link_from_meta_leaves_our_page_once_its_ad_is_known(staff_client, running):
    """Until then the campaign of the page with that name was the best answer. Afterwards whoever
    came before belongs where the same link leads now."""
    page = Campaign.objects.create(source_system="LANDING_PAGE", utm_campaign="verao", label="Site")
    came = lead(utm_source="instagram", utm_campaign="verao")
    assert came.campaign == page
    staff_client.get(URL)
    ad = Campaign.objects.get(source_system="META")
    Campaign.objects.filter(pk=ad.pk).update(utm_campaign="verao")

    staff_client.get(URL)

    came.refresh_from_db()
    assert came.campaign == came.lead_submissions.get().campaign == ad
    assert came.campaign == lead(utm_source="instagram", utm_campaign="verao").campaign
    changes = AuditEvent.objects.filter(action="UPDATE").values_list("changes", flat=True)
    assert list(changes) == [{"campaign": [str(page.pk), str(ad.pk)]}] * 2  # request and contact


def test_a_request_that_nobody_belongs_to_yet_gets_its_ad_too(staff_client, running):
    waits = LeadSubmission.objects.create(
        source="META_LEAD_FORM",
        idempotency_key="1",
        payload_hash="0" * 64,
        state="NEEDS_REVIEW",
        utm_campaign=running.campaign_id,
    )

    staff_client.get(URL)
    staff_client.get(URL)

    waits.refresh_from_db()
    campaign = Campaign.objects.get()
    assert waits.campaign == campaign
    assert AuditEvent.objects.get().entity_id == waits.pk
    assert AuditEvent.objects.get().changes == {"campaign": [None, str(campaign.pk)]}


def only_one_person(staff, *, keep):
    pair = get_duplicate(duplicate_id=DuplicateCandidate.objects.get().id)
    resolve_duplicate(
        candidate=pair,
        decision="MERGED",
        keep=keep.id,
        expected_version=pair.version,
        actor=staff,
    )


@pytest.mark.parametrize("stays", ["who came with it", "the other"])
def test_an_ad_stays_the_first_touch_of_two_who_are_one(staff_client, staff, running, stays):
    phone = "+351910000009"
    came = lead(phone=phone, utm_campaign=running.campaign_id)
    with time_machine.travel(NOW + timedelta(minutes=1), tick=False):
        later = lead(phone=phone)
        person = came if stays == "who came with it" else later
        only_one_person(staff, keep=person)
        staff_client.get(URL)

    person.refresh_from_db()
    assert person.campaign == Campaign.objects.get()
    assert [request.campaign for request in person.lead_submissions.order_by("received_at")] == [
        person.campaign,
        None,
    ]


@pytest.mark.parametrize(
    ("source", "by_staff", "waited"),
    [
        ("MANUAL", True, False),
        ("LANDING_PAGE", True, False),
        ("LANDING_PAGE", False, False),
        ("LANDING_PAGE", False, True),
    ],
)
def test_an_ad_is_not_the_first_touch_of_someone_who_came_before(
    staff_client, staff, running, source, by_staff, waited
):
    phone = "+351910000009"
    if by_staff:
        create_contact(display_name="Ana Teste", source=source, phone=phone)
    else:
        lead(phone=phone)
    with time_machine.travel(NOW + timedelta(minutes=1), tick=False):
        came = lead(phone=phone, utm_campaign=running.campaign_id)
        if waited:  # it was received before the other had a contact, so times say nothing
            came.lead_submissions.update(received_at=NOW - timedelta(seconds=1))
        only_one_person(staff, keep=came)
        staff_client.get(URL)

    came.refresh_from_db()
    assert (came.source, came.campaign) == (source, None)
    request = came.lead_submissions.exclude(campaign=None).get()
    assert not AuditEvent.objects.filter(entity_id=came.pk, action="UPDATE").exists()
    trail = AuditEvent.objects.get(entity_id=request.pk)
    assert trail.changes == {"campaign": [None, str(request.campaign_id)]}


@pytest.mark.parametrize("status", ["ACTIVE", "PAUSED"])
def test_the_link_of_an_ad_names_its_campaign_by_its_id(staff_client, meta, status):
    """Also when it was paused since: people click first and write later."""
    ad = in_ads_manager(meta, name="Laser", status=status)
    staff_client.get(URL)

    contact = lead(utm_source="meta", utm_medium="paid", utm_campaign=ad.campaign_id)

    assert contact.campaign.external_campaign_id == ad.campaign_id


def test_only_an_ad_is_named_by_its_id(staff_client, running):
    Campaign.objects.create(
        source_system="LANDING_PAGE",
        external_campaign_id=running.campaign_id,
        utm_campaign="primavera",
        label="Site",
    )
    assert lead(utm_campaign=running.campaign_id).campaign is None

    staff_client.get(URL)

    assert lead(utm_campaign=running.campaign_id).campaign.source_system == "META"
    assert lead(utm_campaign="primavera").campaign.label == "Site"


# Creating


def test_a_new_campaign_starts_paused_and_belongs_to_whoever_made_it(staff_client, staff, meta):
    response = create(staff_client, new())

    assert response.status_code == 201
    (made,) = meta.campaigns.values()
    assert response.json() == {
        "external_campaign_id": made.campaign_id,
        "name": "Outono fictício",
        "objective": "OUTCOME_LEADS",
        "status": "PAUSED",
        "delivery": "PAUSED",
        "daily_budget_cents": 1000,
        "lifetime_budget_cents": None,
        "created_at": "2026-09-24T10:00:00+01:00",
        "version": made.version,
    }
    row = Campaign.objects.get()
    assert (row.external_campaign_id, row.label, row.is_active) == (
        made.campaign_id,
        "Outono fictício",
        False,
    )
    trail = AuditEvent.objects.get()
    assert (trail.actor, trail.action, trail.entity_id) == (staff, "CREATE", row.pk)
    assert trail.changes == {
        "name": [None, "Outono fictício"],
        "objective": [None, "OUTCOME_LEADS"],
        "daily_budget_cents": [None, 1000],
    }


def test_the_same_request_again_makes_nothing_new(staff_client, meta):
    body = new()

    first = create(staff_client, body)
    again = create(staff_client, body)

    assert first.status_code == again.status_code == 201
    assert first.json() == again.json()
    assert len(meta.campaigns) == Campaign.objects.count() == AuditEvent.objects.count() == 1

    other = create(staff_client, {**body, "name": "Outra"})
    assert (other.status_code, error(other)["code"]) == (409, "idempotency_conflict")
    assert len(meta.writes) == 1


def test_a_confirmed_request_says_that_the_campaign_exists(staff_client, meta):
    """With what Meta has now or, when Meta can't be read, as it was made. "Nothing was done" would
    have staff make another one."""
    body = new()
    first = create(staff_client, body).json()
    meta.fails["read"] = ProviderUnavailable()

    again = create(staff_client, body)

    assert again.status_code == 201 and again.json() == first
    assert len(meta.writes) == AuditEvent.objects.count() == 1


def test_a_confirmed_request_is_answered_with_what_meta_has_now(staff_client, meta):
    body = new()
    create(staff_client, body)
    (campaign,) = meta.campaigns.values()
    FakeAds.update_campaign(meta, campaign=campaign, changes={"name": "Do Gestor de anúncios"})

    again = create(staff_client, body)
    assert (again.status_code, again.json()["name"]) == (201, "Do Gestor de anúncios")


def test_a_new_campaign_whose_answer_was_lost_can_be_confirmed(staff_client, staff, meta):
    body, meta.loses_answers = new(), True

    lost = create(staff_client, body)

    # Not a 4xx, which would say that there is no campaign.
    assert (lost.status_code, error(lost)["code"]) == (503, "outcome_unknown")
    attempt = AuditEvent.objects.get()
    assert (attempt.actor, attempt.action, str(attempt.entity_id)) == (staff, "CREATE", body["id"])
    assert attempt.changes["outcome"] == [None, "UNKNOWN"]

    meta.loses_answers = False
    staff_client.get(URL)  # the page reads everything again after any attempt
    assert create(staff_client, body).status_code == 201
    assert len(meta.campaigns) == Campaign.objects.count() == 1
    confirmed = AuditEvent.objects.exclude(pk=attempt.pk).get()
    assert (confirmed.actor, confirmed.entity_id) == (staff, Campaign.objects.get().pk)


def test_after_a_week_nobody_can_tell_so_it_is_not_sent_again(staff, meta):
    """Meta would no longer know the key, and make a second campaign."""
    request = {"request_key": uuid.uuid4(), "name": "Outono fictício", "actor": staff}
    request |= {"objective": "OUTCOME_LEADS", "daily_budget_cents": 1000}
    meta.loses_answers = True
    with pytest.raises(OutcomeUnknown):
        create_ad_campaign(**request)
    meta.loses_answers = False

    with time_machine.travel(NOW + timedelta(days=7), tick=False), pytest.raises(OutcomeUnknown):
        create_ad_campaign(**request)
    assert len(meta.writes) == len(meta.campaigns) == 1


@pytest.mark.django_db(transaction=True)
def test_what_was_asked_is_kept_before_meta_hears_of_it(staff_client, meta):
    """The server can stop while it waits. And the same request at the same time waits too."""
    body, kept, second = new(), [], {}

    def make_slowly(**request):
        thread, _, found = in_thread(lambda: AdCampaignRequest.objects.get().asked)
        finish(thread)
        kept.extend(found)
        again = {**body, "request_key": uuid.UUID(body["id"]), "actor": None}
        del again["id"]
        second["run"] = in_thread(lambda: create_ad_campaign(**again))
        assert is_blocked(second["run"][1])
        return FakeAds.create_campaign(meta, **request)

    meta.create_campaign = make_slowly
    made = create(staff_client, body).json()

    asked = {"name": "Outono fictício", "objective": "OUTCOME_LEADS", "daily_budget_cents": 1000}
    assert kept == [asked]
    thread, _, outcome = second["run"]
    finish(thread)
    assert outcome[0].campaign_id == made["external_campaign_id"]
    assert len(meta.campaigns) == Campaign.objects.count() == AuditEvent.objects.count() == 1


@pytest.mark.parametrize(
    ("wrong", "field"),
    [
        ({"id": "1"}, "id"),
        ({"name": "  "}, "name"),
        ({"name": "N" * 201}, "name"),
        ({"objective": "OUTCOME_SALES"}, "objective"),
        ({"daily_budget_cents": 0}, "daily_budget_cents"),
        ({"daily_budget_cents": 10.5}, "daily_budget_cents"),
        ({"status": "ACTIVE"}, "status"),  # it always starts paused
    ],
)
def test_wrong_values_never_reach_meta(staff_client, meta, wrong, field):
    response = create(staff_client, new(**wrong))

    assert response.status_code == 400 and list(error(response)["details"]) == [field]
    assert meta.writes == []


def test_what_meta_refuses_is_explained_beside_the_value(staff_client, meta):
    refused = create(staff_client, new(daily_budget_cents=99))

    assert refused.status_code == 400
    assert error(refused)["details"] == {
        "daily_budget_cents": ["O orçamento diário mínimo é de 1,00 €."]
    }
    assert not Campaign.objects.exists() and not AuditEvent.objects.exists()
    assert create(staff_client, new(daily_budget_cents=100)).status_code == 201


# Changing


@pytest.mark.parametrize(
    ("changes", "before"),
    [
        ({"name": "Verão renomeado"}, "Verão fictício"),
        ({"status": "PAUSED"}, "ACTIVE"),
        ({"daily_budget_cents": 2500}, 1500),
    ],
)
def test_staff_change_a_name_a_budget_or_pause_it(
    staff_client, staff, meta, running, changes, before
):
    staff_client.get(URL)

    response = change(staff_client, running, **changes)

    assert response.status_code == 200
    now = meta.campaigns[running.campaign_id]
    assert response.json()["version"] == now.version != running.version
    (field, value), *_ = changes.items()
    assert response.json()[field] == getattr(now, field) == value
    assert meta.writes == [changes]
    row = Campaign.objects.get()
    assert (row.label, row.is_active) == (now.name, now.status == "ACTIVE")
    trail = AuditEvent.objects.get()
    assert (trail.actor, trail.action, trail.entity_id) == (staff, "UPDATE", row.pk)
    assert trail.changes == {field: [before, value]}


def test_a_paused_campaign_starts_again(staff_client, meta, running):
    staff_client.get(URL)
    paused = change(staff_client, running, status="PAUSED").json()

    response = change(staff_client, replace(running, status="PAUSED"), status="ACTIVE")

    assert response.json()["version"] == running.version != paused["version"]
    assert Campaign.objects.get().is_active


def test_only_what_is_different_is_sent(staff_client, meta, running):
    staff_client.get(URL)
    change(staff_client, running, name="Verão renomeado", status="ACTIVE", daily_budget_cents=1500)
    assert meta.writes == [{"name": "Verão renomeado"}]

    # From an old page, but it asks for what is there already.
    response = change(staff_client, running, name="Verão renomeado")

    assert response.status_code == 200 and response.json()["name"] == "Verão renomeado"
    assert len(meta.writes) == AuditEvent.objects.count() == 1


def test_a_change_from_an_old_page_is_refused(staff_client, meta, running):
    staff_client.get(URL)
    # In Ads Manager. Meta doesn't move its own date when only a budget changes.
    FakeAds.update_campaign(meta, campaign=running, changes={"daily_budget_cents": 2000})

    response = change(staff_client, running, daily_budget_cents=2500)

    assert (response.status_code, error(response)["code"]) == (409, "conflict")
    assert meta.writes == [] and not AuditEvent.objects.exists()


def test_a_change_whose_answer_was_lost_is_not_made_twice(staff_client, staff, meta, running):
    staff_client.get(URL)
    meta.loses_answers = True

    lost = change(staff_client, running, daily_budget_cents=2500)

    assert (lost.status_code, error(lost)["code"]) == (503, "outcome_unknown")
    trail = AuditEvent.objects.get()
    assert (trail.actor, trail.entity_id) == (staff, Campaign.objects.get().pk)
    assert trail.changes == {"daily_budget_cents": [1500, 2500], "outcome": [None, "UNKNOWN"]}

    meta.loses_answers = False
    again = change(staff_client, running, daily_budget_cents=2500)
    assert again.status_code == 200 and again.json()["daily_budget_cents"] == 2500
    assert len(meta.writes) == 1


@pytest.mark.parametrize("seen_by", ["the same change", "another change", "the list"])
def test_a_lost_change_is_confirmed_once_meta_shows_it(staff_client, staff, meta, running, seen_by):
    """The campaign is paused on Meta, so it can't go on being active here."""
    staff_client.get(URL)
    meta.loses_answers = True
    change(staff_client, running, status="PAUSED")
    meta.loses_answers = False
    lost = AuditEvent.objects.get()

    with time_machine.travel(NOW + timedelta(seconds=1), tick=False):
        if seen_by == "the same change":
            assert change(staff_client, running, status="PAUSED").status_code == 200
        elif seen_by == "another change":
            paused = replace(running, status="PAUSED")
            assert change(staff_client, paused, name="Verão renomeado").status_code == 200
        else:
            staff_client.get(URL)

    assert not Campaign.objects.get().is_active
    confirmed = AuditEvent.objects.get(changes__outcome=["UNKNOWN", "CONFIRMED"])
    assert confirmed.changes["status"] == ["ACTIVE", "PAUSED"]
    assert (confirmed.actor, confirmed.entity_id) == (
        None if seen_by == "the list" else staff,
        lost.entity_id,
    )
    with time_machine.travel(NOW + timedelta(seconds=2), tick=False):
        staff_client.get(URL)
    assert AuditEvent.objects.filter(changes__outcome=["UNKNOWN", "CONFIRMED"]).count() == 1


def test_a_lost_change_that_was_never_made_is_not_confirmed(staff_client, staff, meta, running):
    staff_client.get(URL)
    meta.fails["write"] = ProviderUnavailable()
    assert change(staff_client, running, daily_budget_cents=2500).status_code == 503
    del meta.fails["write"]
    with time_machine.travel(NOW + timedelta(seconds=1), tick=False):
        staff_client.get(URL)
    lost = AuditEvent.objects.get()

    assert change(staff_client, running, daily_budget_cents=2500).status_code == 200
    assert meta.writes == [{"daily_budget_cents": 2500}]
    with time_machine.travel(NOW + timedelta(seconds=2), tick=False):
        staff_client.get(URL)
    made = AuditEvent.objects.exclude(pk=lost.pk).get()
    assert made.changes == {"daily_budget_cents": [1500, 2500]}


def test_two_lists_at_once_confirm_a_lost_change_once(staff_client, meta, running):
    staff_client.get(URL)
    meta.loses_answers = True
    change(staff_client, running, status="PAUSED")
    as_the_slower_one_read_it = Campaign.objects.get()

    with time_machine.travel(NOW + timedelta(seconds=1), tick=False):
        staff_client.get(URL)
        _follow(as_the_slower_one_read_it, meta.campaigns[running.campaign_id])

    assert confirmed() == [{"status": "PAUSED"}]


def confirmed():
    rows = AuditEvent.objects.filter(changes__outcome=["UNKNOWN", "CONFIRMED"])
    return [
        {field: asked for field, (_, asked) in row.changes.items() if field != "outcome"}
        for row in rows.order_by("occurred_at")
    ]


def test_every_lost_change_is_followed_until_meta_shows_it(staff_client, meta, running):
    """Meta can take a moment. What else staff change meanwhile must not make the app forget."""
    staff_client.get(URL)
    meta.fails["write"] = ProviderUnavailable()
    lost = [{"name": "Nome novo"}, {"daily_budget_cents": 2500}]
    for changes in (*lost, lost[0]):
        assert change(staff_client, running, **changes).status_code == 503
    del meta.fails["write"]
    assert change(staff_client, running, status="PAUSED").status_code == 200
    assert confirmed() == []

    for minute, changes in enumerate(lost, 1):
        with time_machine.travel(NOW + timedelta(minutes=minute), tick=False):
            FakeAds.update_campaign(meta, campaign=running, changes=changes)
            staff_client.get(URL)
            staff_client.get(URL)
        assert confirmed() == lost[:minute]


@pytest.mark.parametrize(
    ("then", "confirms"),
    [
        ({"status": "PAUSED"}, [{"name": "Nome novo"}]),  # only the name is still open
        ({"name": "Outro nome"}, []),  # whether it was "Nome novo" before that, nobody can tell
        ({"name": "Nome novo", "status": "PAUSED"}, []),  # made now, and audited as such
    ],
)
def test_a_change_that_is_made_settles_what_it_sets(staff_client, meta, running, then, confirms):
    staff_client.get(URL)
    asked = {"name": "Nome novo", "status": "PAUSED"}
    meta.fails["write"] = ProviderUnavailable()
    assert change(staff_client, running, **asked).status_code == 503
    del meta.fails["write"]
    assert change(staff_client, running, **then).status_code == 200

    with time_machine.travel(NOW + timedelta(minutes=1), tick=False):
        FakeAds.update_campaign(meta, campaign=running, changes=asked)
        staff_client.get(URL)

    assert confirmed() == confirms
    assert Campaign.objects.get().label == "Nome novo"


@pytest.mark.parametrize("why", ["an old page", "Meta says no", "the wrong budget"])
def test_what_meta_shows_is_kept_although_the_next_change_is_refused(
    staff_client, staff, meta, running, why
):
    staff_client.get(URL)
    meta.loses_answers = True
    change(staff_client, running, status="PAUSED")
    meta.loses_answers = False
    page, changes = replace(running, status="PAUSED"), {"name": "Outro nome"}
    if why == "an old page":
        page = running
    elif why == "Meta says no":
        meta.fails["write"] = AdsThrottled()
    else:
        changes = {"lifetime_budget_cents": 9000}

    refused = change(staff_client, page, **changes)

    assert refused.status_code == (409 if why == "an old page" else 400)
    assert not Campaign.objects.get().is_active
    assert confirmed() == [{"status": "PAUSED"}]
    assert AuditEvent.objects.get(changes__outcome=["UNKNOWN", "CONFIRMED"]).actor == staff


def test_nothing_newer_is_seen_between_the_check_and_the_write(staff_client, running, monkeypatch):
    """Through the live client. A second look before the write could see a newer change, and write
    over it all the same."""
    staff_client.get(URL)
    on_meta = {
        "id": running.campaign_id,
        "account_id": "9001",
        "name": running.name,
        "objective": running.objective,
        "status": running.status,
        "effective_status": running.delivery,
        "daily_budget": "1500",
        "created_time": "2026-09-24T10:00:00+0100",
        "updated_time": "2026-09-24T10:00:00+0100",
    }
    answers, asked = [], []

    def exchange(host, method, path, headers, body, *, keep_refusals):
        asked.append((method, json.loads(body) if body else None))
        return 200, json.dumps(answers.pop(0)).encode()

    monkeypatch.setattr(meta_ads, "_exchange", exchange)
    live = meta_ads.MetaAds(access_token="fictional-token", account_id="9001", version="v27.0")
    monkeypatch.setattr(providers, "ads", lambda: live)

    answers[:] = [{**on_meta, "daily_budget": "3000"}]  # in Ads Manager, since the page was read
    assert change(staff_client, running, daily_budget_cents=2500).status_code == 409
    assert asked == [("GET", None)]

    asked.clear()
    answers[:] = [on_meta, {"success": True}, {**on_meta, "daily_budget": "2500"}]
    assert change(staff_client, running, daily_budget_cents=2500).status_code == 200
    assert asked == [("GET", None), ("POST", {"daily_budget": 2500}), ("GET", None)]


def test_what_changes_in_ads_manager_at_that_moment_stays(staff_client, meta, running):
    """Meta has no writes that depend on what was read, so between the two someone can change the
    campaign there. Only the values that staff change here are sent."""
    staff_client.get(URL)

    def changed_meanwhile(*, campaign, changes):
        there = {"name": "Do Gestor de anúncios", "daily_budget_cents": 3000}
        FakeAds.update_campaign(meta, campaign=campaign, changes=there)
        return FakeAds.update_campaign(meta, campaign=campaign, changes=changes)

    meta.update_campaign = changed_meanwhile
    now = change(staff_client, running, daily_budget_cents=2500).json()

    assert (now["name"], now["daily_budget_cents"]) == ("Do Gestor de anúncios", 2500)
    assert Campaign.objects.get().label == "Do Gestor de anúncios"


@pytest.mark.parametrize(
    ("has", "asked"),
    [
        ({"daily_budget_cents": None}, "daily_budget_cents"),
        ({"daily_budget_cents": None, "lifetime_budget_cents": 90000}, "daily_budget_cents"),
        ({}, "lifetime_budget_cents"),
    ],
)
def test_a_campaign_keeps_the_kind_of_budget_it_has(staff_client, meta, running, has, asked):
    """Setting the other kind would take the budgets of its ad sets away."""
    campaign = meta.campaigns[running.campaign_id] = replace(running, **has)
    staff_client.get(URL)

    response = change(staff_client, campaign, **{asked: 5000})

    assert response.status_code == 400 and list(error(response)["details"]) == [asked]
    assert meta.writes == []


def test_a_total_budget_can_change_too(staff_client, meta, running):
    campaign = replace(running, daily_budget_cents=None, lifetime_budget_cents=90000)
    meta.campaigns[running.campaign_id] = campaign
    staff_client.get(URL)

    assert change(staff_client, campaign, lifetime_budget_cents=95000).status_code == 200
    assert meta.writes == [{"lifetime_budget_cents": 95000}]


@pytest.mark.parametrize(
    ("wrong", "field"),
    [
        ({"status": "DELETED"}, "status"),
        ({"name": ""}, "name"),
        ({"daily_budget_cents": 0}, "daily_budget_cents"),
        ({"version": ""}, "version"),
        ({"name": "Outro", "objective": "OUTCOME_TRAFFIC"}, "objective"),  # Meta can't change it
        ({}, "non_field_errors"),
    ],
)
def test_wrong_changes_never_reach_meta(staff_client, meta, running, wrong, field):
    staff_client.get(URL)
    meta.fails["read"] = AssertionError("asked")

    response = change(staff_client, running, **wrong)

    assert response.status_code == 400 and list(error(response)["details"]) == [field]
    assert meta.writes == []


def test_a_campaign_that_is_not_there(staff_client, meta, running):
    assert change(staff_client, running, name="Outro").status_code == 404  # never listed here
    staff_client.get(URL)
    del meta.campaigns[running.campaign_id]

    gone = change(staff_client, running, name="Outro")

    assert (gone.status_code, error(gone)["code"]) == (400, "provider_not_found")


@pytest.mark.django_db(transaction=True)
def test_people_who_come_from_the_ad_do_not_wait_for_a_change(staff_client, meta, running):
    staff_client.get(URL)
    contacts = []

    def write_slowly(*, campaign, changes):
        thread, _, outcome = in_thread(lambda: lead(utm_campaign=campaign.campaign_id))
        finish(thread)
        contacts.extend(outcome)
        return FakeAds.update_campaign(meta, campaign=campaign, changes=changes)

    meta.update_campaign = write_slowly
    assert change(staff_client, running, daily_budget_cents=2500).status_code == 200
    assert contacts[0].campaign.external_campaign_id == running.campaign_id


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lost", [False, True])
def test_a_campaign_that_is_changing_takes_no_other_change(
    staff_client, staff, meta, running, lost
):
    """Not even once the first is over without an answer: nobody saw how it ended."""
    staff_client.get(URL)
    sent, second = [], []

    def write_slowly(*, campaign, changes):
        sent.append(changes)
        if len(sent) == 1:
            thread, _, outcome = in_thread(
                lambda: change_ad_campaign(
                    campaign_id=campaign.campaign_id,
                    expected_version=running.version,
                    changes={"daily_budget_cents": 9900},
                    actor=staff,
                )
            )
            finish(thread)
            second.extend(outcome)
        if lost:
            raise ProviderUnavailable()
        return FakeAds.update_campaign(meta, campaign=campaign, changes=changes)

    meta.update_campaign = write_slowly
    first = change(staff_client, running, daily_budget_cents=2500)

    assert first.status_code == (503 if lost else 200)
    assert second[0].default_code == "conflict"
    assert sent == [{"daily_budget_cents": 2500}]


# What Meta doesn't do


@pytest.mark.parametrize(
    ("failure", "code", "says"),
    [
        (AdsThrottled(), "ads_throttled", "daqui a alguns minutos"),
        (MetaAuthorizationRequired(), "meta_authorization_required", "autoriz"),
        (MetaNotConfigured(), "meta_not_configured", "configurada"),
        (ProviderNotFound(), "provider_not_found", "já não existe"),
        (ProviderUnavailable(dispatched=False), "provider_unavailable", "não respondeu"),
        (AdsRejected("Limite de campanhas."), "ads_rejected", "Limite de campanhas."),
        (AdsRejected(), "ads_rejected", "não aceitou"),
        # The page has no such field, so it says it where people look.
        (AdsRejected("Conta sem saldo.", field="status"), "ads_rejected", "Conta sem saldo."),
    ],
)
def test_staff_are_told_why_nothing_was_done(staff_client, meta, running, failure, code, says):
    staff_client.get(URL)
    meta.fails["write"] = failure

    for response in (create(staff_client, new()), change(staff_client, running, name="Outro")):
        assert (response.status_code, error(response)["code"]) == (400, code)
        assert says in error(response)["message"]
    assert not AuditEvent.objects.exists()


def test_nothing_was_done_when_the_campaign_could_not_be_read(staff_client, meta, running):
    staff_client.get(URL)
    meta.fails["read"] = ProviderUnavailable()

    for response in (staff_client.get(URL), change(staff_client, running, name="Outro")):
        assert (response.status_code, error(response)["code"]) == (400, "provider_unavailable")
    assert meta.writes == [] and not AuditEvent.objects.exists()


# Numbers


def numbers(client, start="2026-09-01", end="2026-09-24"):
    return client.get(f"{URL}/metrics", {"start": start, "end": end})


def test_each_campaign_has_what_meta_counted_on_those_days(staff_client, meta, running):
    unseen = in_ads_manager(meta, name="Outono fictício")
    for day, spent in ((date(2026, 8, 31), 1), (date(2026, 9, 1), 1000), (date(2026, 9, 24), 250)):
        meta.add_day(day=day, insight=CampaignInsight(running.campaign_id, spent, 90, clicks=4))

    body = numbers(staff_client).json()

    assert body["currency"] == "EUR"
    assert sorted(body["campaigns"], key=lambda campaign: -campaign["spend_cents"]) == [
        {
            "external_campaign_id": running.campaign_id,
            "name": "Verão fictício",
            "spend_cents": 1250,
            "reach": 90,
            "clicks": 8,
        },
        # Meta leaves out a campaign that it showed to nobody.
        {
            "external_campaign_id": unseen.campaign_id,
            "name": "Outono fictício",
            "spend_cents": 0,
            "reach": 0,
            "clicks": 0,
        },
    ]


def test_with_the_numbers_come_new_campaigns_and_the_people_they_brought(staff_client, running):
    came = lead(utm_campaign=running.campaign_id)

    assert numbers(staff_client).status_code == 200

    came.refresh_from_db()
    assert came.campaign.external_campaign_id == running.campaign_id


@pytest.mark.parametrize("asked", ["read", "numbers"])
@pytest.mark.parametrize(
    ("failure", "code", "says"),
    [
        (AdsThrottled(), "ads_throttled", "daqui a alguns minutos"),
        (MetaAuthorizationRequired(), "meta_authorization_required", "autoriz"),
        (MetaNotConfigured(), "meta_not_configured", "configurada"),
        (ProviderUnavailable(), "provider_unavailable", "não respondeu"),
        (AdsRejected(), "ads_rejected", "não aceitou o pedido"),
    ],
)
def test_numbers_that_meta_does_not_give_are_not_zero(
    staff_client, meta, running, asked, failure, code, says
):
    meta.fails[asked] = failure

    response = numbers(staff_client)

    assert (response.status_code, error(response)["code"]) == (400, code)
    assert says in error(response)["message"]


def test_meta_is_not_asked_for_days_that_make_no_sense(staff_client, meta):
    meta.fails["read"] = AssertionError("asked")

    for start, end in (("2026-09-24", "2026-09-01"), ("ontem", "2026-09-24")):
        assert error(numbers(staff_client, start, end))["code"] == "validation_error"


def test_campaigns_need_sign_in(client, meta, running):
    for response in (
        client.get(URL),
        numbers(client),
        create(client, new()),
        change(client, running, name="X"),
    ):
        assert response.status_code in (401, 403)
    assert meta.writes == [] and not Campaign.objects.exists()


def lead(phone=None, **utm):
    """Someone leaves their details on the landing page."""
    return submit_lead(
        source="LANDING_PAGE",
        idempotency_key=str(uuid.uuid4()),
        name="Ana Teste",
        phone=phone or f"+351910000{next(_numbers)}",
        email=None,
        privacy_accepted=True,
        marketing_opt_in=False,
        policy_version="1.0",
        utm=utm,
    ).submission.contact
