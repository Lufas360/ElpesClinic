import pytest
from django.contrib.auth import get_user_model
from django.db import connection
from django.test import Client

from apps.accounts.models import GoogleCalendarConnection
from apps.accounts.services import save_google_connection
from apps.core.models import AuditEvent


@pytest.mark.django_db
def test_grant_is_encrypted_and_survives_a_new_session(staff, client, settings):
    settings.INTEGRATIONS = "live"
    grant = save_google_connection(
        actor=staff,
        google_subject="fictional-google-subject",
        account_email="staff@example.invalid",
        refresh_token="fictional-refresh-secret",
        scopes="openid email https://www.googleapis.com/auth/calendar.events",
    )
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT refresh_token, google_subject, account_email "
            "FROM accounts_googlecalendarconnection WHERE id = %s",
            [grant.id],
        )
        stored = cursor.fetchone()
    assert all(isinstance(value, bytes) for value in stored)
    assert all(b"fictional-" not in value for value in stored)
    assert (
        GoogleCalendarConnection.objects.get(user=staff).refresh_token == "fictional-refresh-secret"
    )

    client.force_login(staff)
    result = client.get("/api/v1/google-calendar/connection")
    assert result.status_code == 200
    assert result.json()["state"] == "CONNECTED"
    assert "fictional" not in str(result.json())
    assert "refresh_token" not in result.json()
    assert AuditEvent.objects.filter(entity_id=grant.id, action="LINK").exists()
    assert "fictional" not in str(AuditEvent.objects.get(entity_id=grant.id).changes)


@pytest.mark.django_db
def test_connection_status_is_scoped_to_current_staff(staff, staff_client, settings):
    settings.INTEGRATIONS = "live"
    save_google_connection(
        actor=staff,
        google_subject="first-subject",
        account_email="first@example.invalid",
        refresh_token="first-refresh",
        scopes="calendar.events",
    )
    other = get_user_model().objects.create_user(username="outro", display_name="Outra Equipa")
    other_client = Client()
    other_client.force_login(other)
    assert other_client.get("/api/v1/google-calendar/connection").json()["state"] == "DISCONNECTED"
    assert staff_client.get("/api/v1/google-calendar/connection").json()["state"] == "CONNECTED"
    other_client.logout()
    assert other_client.get("/api/v1/google-calendar/connection").status_code == 401


@pytest.mark.django_db
def test_reconnecting_replaces_only_the_same_staff_grant(staff, settings):
    settings.INTEGRATIONS = "live"
    other = get_user_model().objects.create_user(username="outro")
    original = save_google_connection(
        actor=staff,
        google_subject="first-subject",
        account_email="first@example.invalid",
        refresh_token="first-refresh",
        scopes="calendar.events",
    )
    save_google_connection(
        actor=other,
        google_subject="other-subject",
        account_email="other@example.invalid",
        refresh_token="other-refresh",
        scopes="calendar.events",
    )
    updated = save_google_connection(
        actor=staff,
        google_subject="new-subject",
        account_email="new@example.invalid",
        refresh_token="new-refresh",
        scopes="calendar.events",
    )
    assert updated.id == original.id
    assert GoogleCalendarConnection.objects.get(user=staff).refresh_token == "new-refresh"
    assert GoogleCalendarConnection.objects.get(user=other).refresh_token == "other-refresh"


@pytest.mark.django_db
def test_demonstration_never_claims_a_live_connection(staff, staff_client, settings):
    settings.INTEGRATIONS = "fake"
    save_google_connection(
        actor=staff,
        google_subject="test-subject",
        account_email="staff@example.invalid",
        refresh_token="test-refresh",
        scopes="calendar.events",
    )
    assert staff_client.get("/api/v1/google-calendar/connection").json()["state"] == "DEMO"
