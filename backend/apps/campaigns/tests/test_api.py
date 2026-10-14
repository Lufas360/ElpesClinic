import pytest

from apps.campaigns.models import Campaign

pytestmark = pytest.mark.django_db


def test_campaign_list_is_built(staff_client):
    Campaign.objects.create(source_system="LANDING_PAGE", label="Verão", utm_campaign="verao")

    assert [c["label"] for c in staff_client.get("/api/v1/campaigns").json()] == ["Verão"]


def test_summary_needs_dates_and_is_501_until_built(staff_client):
    assert staff_client.get("/api/v1/campaigns/summary").status_code == 400
    response = staff_client.get(
        "/api/v1/campaigns/summary", {"start": "2026-09-01", "end": "2026-09-30"}
    )
    assert response.status_code == 501


def test_summary_refuses_a_range_that_ends_before_it_starts(staff_client):
    response = staff_client.get(
        "/api/v1/campaigns/summary", {"start": "2026-09-30", "end": "2026-09-01"}
    )

    assert response.status_code == 400
    assert "end" in response.json()["error"]["details"]
