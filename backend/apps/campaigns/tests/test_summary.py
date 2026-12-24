"""Leads and what came of them, by source and campaign (RF-27). Fictional records only."""

import uuid
from datetime import UTC, date, datetime, timedelta

import pytest
import time_machine

from apps.campaigns.models import Campaign
from apps.campaigns.selectors import campaign_summary
from apps.campaigns.services import submit_lead
from apps.contacts.models import ANONYMIZED_NAME, Contact
from apps.contacts.selectors import get_duplicate
from apps.contacts.services import create_contact, resolve_duplicate
from apps.scheduling.models import Appointment, Calendar

pytestmark = pytest.mark.django_db

SEPTEMBER = {"start": date(2026, 9, 1), "end": date(2026, 9, 30)}
_numbers = iter(range(100, 999))


@pytest.fixture
def campaigns():
    return {
        "verao": Campaign.objects.create(
            source_system="LANDING_PAGE", utm_campaign="verao", label="Verão"
        ),
        "laser": Campaign.objects.create(
            source_system="META",
            external_campaign_id="23850001",
            utm_campaign="laser",
            label="Laser",
        ),
    }


def lead(at=datetime(2026, 9, 10, 12, tzinfo=UTC), phone=None, form="LANDING_PAGE", **utm):
    """Someone leaves their details on the landing page, or in the website's form."""
    with time_machine.travel(at, tick=False):
        return submit_lead(
            source=form,
            idempotency_key=str(uuid.uuid4()),
            name="Ana Teste",
            phone=phone or f"+351910000{next(_numbers)}",
            email=None,
            privacy_accepted=True,
            marketing_opt_in=False,
            policy_version="1.0",
            utm=utm,
        ).submission.contact


@pytest.fixture
def appointment(staff):
    calendar = Calendar.objects.create(google_calendar_id="c@example.invalid", label="Clínica")

    def book(contact, state="CONFIRMED", **changes):
        starts_at = datetime(2026, 10, 1, 9, tzinfo=UTC)
        return Appointment.objects.create(
            calendar=calendar,
            contact=contact,
            created_by=staff,
            starts_at=starts_at,
            ends_at=starts_at + timedelta(minutes=45),
            client_request_key=uuid.uuid4(),
            state=state,
            **{"sync_state": "SYNCED", "google_event_id": str(uuid.uuid4()), **changes},
        )

    return book


def summary(client, start="2026-09-01", end="2026-09-30"):
    return client.get("/api/v1/campaigns/summary", {"start": start, "end": end})


def rows(**period):
    return {
        (row["source"], row["label"]): (row["leads"], row["booked"], row["attended"])
        for row in campaign_summary(**(period or SEPTEMBER))
    }


def test_each_source_and_campaign_counts_its_people_and_what_came_of_them(campaigns, appointment):
    first, second, third = (lead(utm_campaign="verao") for _ in range(3))
    appointment(first, "ATTENDED")
    appointment(first)  # another one doesn't count twice
    appointment(second, "NO_SHOW")
    appointment(third, "CANCELLED")
    lead()
    create_contact(display_name="Rui Teste", source="WHATSAPP")
    Contact.objects.filter(display_name="Rui Teste").update(
        entered_at=datetime(2026, 9, 5, tzinfo=UTC)
    )

    assert rows() == {
        ("LANDING_PAGE", "Verão"): (3, 2, 1),
        ("LANDING_PAGE", "Sem campanha"): (1, 0, 0),
        (None, "Laser"): (0, 0, 0),  # running, with nobody yet
        ("WHATSAPP", "Sem campanha"): (1, 0, 0),
    }


def test_the_source_is_that_of_the_contacts_also_inside_a_campaign(
    staff_client, campaigns, appointment
):
    """Where people came from means the same here as in Contactos. An ad can lead to both forms."""
    for _ in range(3):
        lead(utm_campaign="verao")
    lead(utm_campaign="laser")
    lead()
    for _ in range(2):
        appointment(lead(form="WEBSITE_FORM", utm_campaign="laser"))

    listed = summary(staff_client).json()

    assert [
        (row["label"], row["source_system"], row["source"], row["leads"], row["booked"])
        for row in listed
    ] == [
        ("Laser", "META", "WEBSITE_FORM", 2, 2),
        ("Laser", "META", "LANDING_PAGE", 1, 0),
        ("Verão", "LANDING_PAGE", "LANDING_PAGE", 3, 0),
        ("Sem campanha", None, "LANDING_PAGE", 1, 0),
    ]
    for source in ("LANDING_PAGE", "WEBSITE_FORM"):
        found = staff_client.get("/api/v1/contacts", {"source": source}).json()["count"]
        assert found == sum(row["leads"] for row in listed if row["source"] == source)


def test_what_nobody_recorded_or_google_never_had_is_no_conversion(campaigns, appointment):
    waiting, refused = lead(utm_campaign="verao"), lead(utm_campaign="verao")
    appointment(waiting, "EXPIRED")  # over, and nobody said whether they came
    appointment(refused, sync_state="FAILED", google_event_id=None)

    assert rows()["LANDING_PAGE", "Verão"] == (2, 1, 0)


@pytest.mark.parametrize(
    ("at", "counted"),
    [
        (datetime(2026, 8, 31, 22, 59, tzinfo=UTC), 0),  # 23:59 on 31 August
        (datetime(2026, 8, 31, 23, 0, tzinfo=UTC), 1),  # midnight
        (datetime(2026, 9, 30, 22, 59, tzinfo=UTC), 1),
        (datetime(2026, 9, 30, 23, 0, tzinfo=UTC), 0),
    ],
)
def test_the_period_is_whole_days_in_lisbon(campaigns, at, counted):
    lead(at, utm_campaign="verao")

    assert sum(leads for leads, _, _ in rows().values()) == counted


@pytest.mark.parametrize("source", ["meta", "Instagram ", "threads", "an"])
def test_an_ad_that_leads_to_the_landing_page_keeps_its_campaign(campaigns, source):
    """The link of the ad names the campaign; the form it opens is ours."""
    contact = lead(utm_source=source, utm_medium="paid", utm_campaign="laser")

    assert (contact.source, contact.campaign) == ("LANDING_PAGE", campaigns["laser"])
    assert rows()["LANDING_PAGE", "Laser"] == (1, 0, 0)


@pytest.mark.parametrize("source", ["newsletter", " Google "])
def test_a_link_that_says_it_is_from_elsewhere_is_never_an_ad_on_meta(campaigns, source):
    assert lead(utm_source=source, utm_campaign="laser").campaign is None
    assert lead(utm_source=source, utm_campaign="verao").campaign == campaigns["verao"]


def test_a_campaign_of_the_page_comes_before_an_ad_with_the_same_name(campaigns):
    Campaign.objects.create(
        source_system="LANDING_PAGE", utm_campaign="laser", label="Laser (site)"
    )

    assert lead(utm_campaign="laser").campaign.label == "Laser (site)"
    assert lead(utm_campaign="laser", utm_source="Facebook").campaign == campaigns["laser"]


def test_one_person_is_one_lead_after_a_merge(campaigns, staff, appointment):
    kept = lead(utm_campaign="verao", phone="+351910000001")
    left = lead(datetime(2026, 9, 12, tzinfo=UTC), phone="+351910000001")
    appointment(left, "ATTENDED")
    pair = get_duplicate(duplicate_id=kept_pair(kept, left).id)
    resolve_duplicate(
        candidate=pair, decision="MERGED", keep=kept.id, expected_version=pair.version, actor=staff
    )

    assert rows() == {("LANDING_PAGE", "Verão"): (1, 1, 1), (None, "Laser"): (0, 0, 0)}


def kept_pair(kept, left):
    from apps.contacts.models import DuplicateCandidate

    return DuplicateCandidate.objects.get(contact_a__in=[kept, left], contact_b__in=[kept, left])


def test_whoever_gave_up_was_still_a_lead(staff_client, campaigns, appointment):
    """Contactos stops listing them. Without them an old campaign would look better than it was."""
    stayed, archived, anonymized = (lead(utm_campaign="verao") for _ in range(3))
    for contact in (stayed, archived):
        appointment(contact, "ATTENDED")
    gone = datetime(2027, 9, 20, tzinfo=UTC)
    Contact.objects.filter(pk=archived.pk).update(archived_at=gone)
    Contact.objects.filter(pk=anonymized.pk).update(
        display_name=ANONYMIZED_NAME, anonymized_at=gone, phone=None, phone_index=None
    )

    assert staff_client.get("/api/v1/contacts").json()["count"] == 1
    assert rows()["LANDING_PAGE", "Verão"] == (3, 2, 2)


def test_a_campaign_that_ended_is_listed_only_with_people(campaigns):
    lead(utm_campaign="verao")
    Campaign.objects.update(is_active=False)

    assert rows() == {("LANDING_PAGE", "Verão"): (1, 0, 0)}


def test_the_counts_match_the_contacts_and_more_of_them_cost_nothing(
    staff_client, campaigns, django_assert_num_queries
):
    for _ in range(5):
        lead(utm_campaign="verao")
    with django_assert_num_queries(4):  # session, user, people, running campaigns
        response = summary(staff_client)

    assert response.status_code == 200
    assert response.json()[0] == {
        "campaign": str(campaigns["verao"].id),
        "label": "Verão",
        "source_system": "LANDING_PAGE",
        "external_campaign_id": None,
        "source": "LANDING_PAGE",
        "leads": 5,
        "booked": 0,
        "attended": 0,
    }
    assert sum(row["leads"] for row in response.json()) == Contact.objects.count()


def test_a_source_that_the_app_does_not_know_is_counted_as_it_is(staff_client, campaigns):
    lead()
    Contact.objects.update(source="OLD_LIST")

    assert ("OLD_LIST", 1) in [
        (row["source"], row["leads"]) for row in summary(staff_client).json()
    ]


def test_any_two_days_can_be_asked_for(staff_client, campaigns):
    lead(utm_campaign="verao")

    assert summary(staff_client, "0001-01-01", "9999-12-31").json()[0]["leads"] == 1


def test_the_summary_needs_sign_in(client):
    assert summary(client).status_code == 401
