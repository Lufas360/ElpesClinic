import threading

import pytest
from django.core.cache import cache
from django.db import connection, transaction

from apps.campaigns.api.views import LeadThrottle
from apps.campaigns.models import Campaign, LeadSubmission
from apps.campaigns.services import submit_lead
from apps.contacts.models import ConsentRecord, Contact, DuplicateCandidate
from apps.core.models import AuditEvent
from apps.core.tests.races import finish, in_thread, is_blocked
from apps.journey.models import ClinicService, StageHistory

pytestmark = pytest.mark.django_db
URL = "/api/v1/leads"


@pytest.fixture(autouse=True)
def fresh_throttle():
    cache.clear()


def lead(**overrides):
    body = {
        "source": "LANDING_PAGE",
        "idempotency_key": "form-0001",
        "name": "Joana Teste",
        "phone": "910 000 002",
        "email": "Joana@Exemplo.pt",
        "service": "avaliacao",
        "privacy_accepted": True,
        "marketing_opt_in": False,
        "policy_version": "1.0",
        "utm_campaign": "verao",
    }
    return {**body, **overrides}


def post(client, body):
    return client.post(URL, body, content_type="application/json", HTTP_USER_AGENT="Teste/1.0")


def test_a_valid_lead_creates_submission_contact_card_and_consent(client):
    service = ClinicService.objects.create(code="avaliacao", label="Consulta de avaliação")
    campaign = Campaign.objects.create(
        source_system="LANDING_PAGE", utm_campaign="verao", label="Verão"
    )

    response = post(client, lead())

    assert response.status_code == 201
    assert set(response.json()) == {"submission", "status"}
    submission = LeadSubmission.objects.get()
    contact = submission.contact
    assert (submission.state, submission.campaign) == ("PROCESSED", campaign)
    assert (contact.phone, contact.email, contact.source) == (
        "+351910000002",
        "joana@exemplo.pt",
        "LANDING_PAGE",
    )
    assert contact.campaign == campaign
    card = contact.journey_card
    assert (card.stage, card.service_of_interest) == ("NOVO_CONTACTO", service)
    assert StageHistory.objects.get(card=card).source == "LEAD_INTAKE"
    consents = {c.purpose: c for c in ConsentRecord.objects.filter(contact=contact)}
    assert consents["PRIVACY_TERMS"].decision == "GRANTED"
    assert consents["MARKETING"].decision == "DECLINED"
    assert consents["PRIVACY_TERMS"].user_agent == "Teste/1.0"
    assert AuditEvent.objects.filter(entity_id=contact.id, action="CREATE").exists()


def test_personal_fields_are_encrypted_at_rest(client):
    post(client, lead())

    with connection.cursor() as cursor:
        cursor.execute("SELECT submitted_name, submitted_phone FROM campaigns_leadsubmission")
        raw = b"".join(bytes(v) for v in cursor.fetchone())
    assert b"Joana" not in raw and b"910000002" not in raw


def test_the_same_lead_twice_is_stored_once(client):
    first = post(client, lead())
    second = post(client, lead())

    assert (first.status_code, second.status_code) == (201, 200)
    assert first.json() == second.json()
    assert (LeadSubmission.objects.count(), Contact.objects.count()) == (1, 1)


def test_the_same_key_with_other_data_is_a_conflict_and_changes_nothing(client):
    post(client, lead())

    response = post(client, lead(name="Outra Pessoa"))

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "idempotency_conflict"
    assert (LeadSubmission.objects.count(), Contact.objects.count()) == (1, 1)
    assert LeadSubmission.objects.get().state == "PROCESSED"


@pytest.mark.parametrize(
    ("body", "field"),
    [
        (lead(privacy_accepted=False), "privacy_accepted"),
        (lead(phone=None, email=None), "phone"),
        (lead(phone="12"), "phone"),
        (lead(source="META_LEAD_FORM"), "source"),
    ],
)
def test_invalid_leads_are_400_and_store_nothing(client, body, field):
    response = post(client, body)

    assert response.status_code == 400
    assert field in response.json()["error"]["details"]
    assert not LeadSubmission.objects.exists() and not Contact.objects.exists()


@pytest.mark.parametrize("raw", ["{broken", "[]", '"texto"'])
def test_malformed_bodies_are_400(client, raw):
    response = client.post(URL, raw, content_type="application/json")

    assert response.status_code == 400
    assert not LeadSubmission.objects.exists()


def test_a_matching_phone_flags_a_duplicate_and_never_merges(client):
    post(client, lead())

    post(client, lead(idempotency_key="form-0002", name="J. Teste", email=None))

    assert Contact.objects.count() == 2
    candidate = DuplicateCandidate.objects.get()
    assert (candidate.reasons, candidate.state) == (["PHONE"], "OPEN")


def test_unknown_campaigns_and_services_are_not_created_from_public_input(client):
    post(client, lead(utm_campaign="inventada", service="inexistente"))

    submission = LeadSubmission.objects.get()
    assert submission.campaign is None and submission.utm_campaign == "inventada"
    assert not Campaign.objects.exists() and not ClinicService.objects.exists()


def test_public_lead_intake_is_rate_limited_and_a_forged_forwarded_for_does_not_help(
    client, monkeypatch
):
    monkeypatch.setattr(LeadThrottle, "THROTTLE_RATES", {"leads": "2/hour"})

    codes = [post(client, lead(idempotency_key=f"k-{i}")).status_code for i in range(2)]
    forged = client.post(
        URL,
        lead(idempotency_key="k-2"),
        content_type="application/json",
        HTTP_X_FORWARDED_FOR="198.51.100.9",
    )

    assert codes + [forged.status_code] == [201, 201, 429]
    assert LeadSubmission.objects.count() == 2


def test_a_malformed_email_alone_is_rejected(client):
    response = post(client, lead(phone=None, email="ana@@exemplo"))

    assert response.status_code == 400
    assert "email" in response.json()["error"]["details"]


@pytest.mark.django_db(transaction=True)
def test_simultaneous_leads_with_one_phone_are_still_flagged_as_duplicates():
    from django.db import connection

    barrier, errors = threading.Barrier(2), []

    def submit(key):
        try:
            barrier.wait()
            submit_lead(
                source="LANDING_PAGE",
                idempotency_key=key,
                name=f"Pessoa {key}",
                phone="+351910000005",
                email=None,
                privacy_accepted=True,
                marketing_opt_in=False,
                policy_version="1.0",
            )
        except Exception as error:  # surfaced below
            errors.append(error)
        finally:
            connection.close()

    threads = [threading.Thread(target=submit, args=(key,)) for key in ("a", "b")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert errors == []
    assert Contact.objects.count() == 2
    assert DuplicateCandidate.objects.count() == 1


def test_blank_optional_fields_from_a_plain_html_form_are_accepted(client):
    response = post(client, lead(source_form="", utm_source="", utm_medium="", utm_campaign=""))

    assert response.status_code == 201
    submission = LeadSubmission.objects.get()
    assert submission.utm_source is None and submission.campaign is None


@pytest.mark.django_db(transaction=True)
def test_a_service_retired_during_lead_intake_does_not_drop_the_lead():
    service = ClinicService.objects.create(code="avaliacao", label="Consulta de avaliação")
    with transaction.atomic():
        ClinicService.objects.select_for_update().get(id=service.id)
        thread, pid, outcome = in_thread(
            lambda: submit_lead(
                source="LANDING_PAGE",
                idempotency_key="race-service-0001",
                name="Joana Teste",
                phone="+351910000009",
                email=None,
                service_code="avaliacao",
                privacy_accepted=True,
                marketing_opt_in=False,
                policy_version="1.0",
            )
        )
        assert is_blocked(pid)
        ClinicService.objects.filter(id=service.id).update(is_active=False)

    finish(thread)
    result = outcome[0]
    assert result.created is True
    submission = LeadSubmission.objects.get(id=result.submission.id)
    assert submission.submitted_service is None
    assert submission.contact.journey_card.service_of_interest is None
