import pytest
from django.db import IntegrityError, connection

from apps.campaigns.models import Campaign, LeadSubmission
from apps.contacts.models import ConsentRecord

pytestmark = pytest.mark.django_db


def submission(**fields):
    values = {"source": "LANDING_PAGE", "idempotency_key": "k-1", "payload_hash": "0" * 64}
    return LeadSubmission.objects.create(**{**values, **fields})


def test_reusing_an_idempotency_key_on_the_same_source_is_rejected():
    submission()

    with pytest.raises(IntegrityError):
        submission()


def test_the_same_key_on_another_source_is_a_different_lead():
    submission()
    assert submission(source="WEBSITE_FORM").pk


def test_a_meta_lead_is_stored_once():
    submission(source="META_LEAD_FORM", idempotency_key="a", external_submission_id="lead-1")

    with pytest.raises(IntegrityError):
        submission(source="META_LEAD_FORM", idempotency_key="b", external_submission_id="lead-1")


def test_processed_submission_must_have_its_contact():
    with pytest.raises(IntegrityError):
        submission(state="PROCESSED")


def test_submitted_personal_fields_are_encrypted():
    submission(submitted_name="Carla Teste", submitted_phone="+351900000003")

    with connection.cursor() as cursor:
        cursor.execute("SELECT submitted_name, submitted_phone FROM campaigns_leadsubmission")
        raw = b"".join(bytes(value) for value in cursor.fetchone())
    assert b"Carla" not in raw and b"900000003" not in raw


def test_campaign_utm_is_unique_per_source_system():
    Campaign.objects.create(source_system="LANDING_PAGE", utm_campaign="verao", label="Verão")

    with pytest.raises(IntegrityError):
        Campaign.objects.create(source_system="LANDING_PAGE", utm_campaign="verao", label="Outra")


def test_campaign_external_id_is_unique_per_source_system_and_may_be_missing():
    Campaign.objects.create(source_system="META", external_campaign_id="c-1", label="A")
    Campaign.objects.create(source_system="META", label="Sem ID")
    Campaign.objects.create(source_system="META", label="Também sem ID")
    Campaign.objects.create(source_system="WEBSITE", external_campaign_id="c-1", label="B")

    with pytest.raises(IntegrityError):
        Campaign.objects.create(source_system="META", external_campaign_id="c-1", label="C")


def test_consent_must_name_a_contact_or_a_submission():
    with pytest.raises(IntegrityError):
        ConsentRecord.objects.create(
            purpose="PRIVACY_TERMS", decision="GRANTED", policy_version="1.0", source="LANDING_PAGE"
        )


def test_consent_can_be_recorded_against_a_submission_before_the_contact_exists():
    lead = submission()
    consent = ConsentRecord.objects.create(
        lead_submission=lead,
        purpose="PRIVACY_TERMS",
        decision="GRANTED",
        policy_version="1.0",
        source="LANDING_PAGE",
    )
    assert consent.contact is None
