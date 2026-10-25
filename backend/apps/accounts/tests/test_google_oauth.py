from urllib.parse import parse_qs, urlparse

import pytest
from django.contrib.auth import get_user_model

from apps.accounts.models import GoogleCalendarConnection
from apps.integrations import google_oauth
from apps.integrations.errors import ProviderUnavailable


@pytest.fixture
def live_google(settings):
    settings.INTEGRATIONS = "live"
    settings.GOOGLE_CLIENT_ID = "fictional-client-id"
    settings.GOOGLE_CLIENT_SECRET = "fictional-client-secret"
    settings.GOOGLE_REDIRECT_URI = (
        "https://dashboard.example.invalid/api/v1/google-calendar/oauth/callback"
    )


def start(staff_client):
    response = staff_client.post(
        "/api/v1/google-calendar/oauth/start", content_type="application/json"
    )
    assert response.status_code == 200
    url = response.json()["authorization_url"]
    return url, parse_qs(urlparse(url).query)


@pytest.mark.django_db
def test_oauth_start_requests_offline_access_with_state_and_pkce(staff_client, live_google):
    url, query = start(staff_client)
    assert urlparse(url).netloc == "accounts.google.com"
    assert query["access_type"] == ["offline"]
    assert query["response_type"] == ["code"]
    assert query["code_challenge_method"] == ["S256"]
    assert len(query["state"][0]) >= 32
    assert "https://www.googleapis.com/auth/calendar.events" in query["scope"][0]
    assert "https://www.googleapis.com/auth/calendar.calendarlist.readonly" in query["scope"][0]
    assert "openid" in query["scope"][0]
    assert "email" in query["scope"][0]
    assert "fictional-client-secret" not in url


@pytest.mark.django_db
def test_valid_callback_saves_only_initiating_staff_grant(
    staff, staff_client, live_google, monkeypatch
):
    _, query = start(staff_client)
    seen = []

    def exchange(*, code, code_verifier):
        seen.append((code, code_verifier))
        return {
            "access_token": "fictional-access",
            "refresh_token": "fictional-refresh",
            "scope": query["scope"][0],
        }

    monkeypatch.setattr(google_oauth, "exchange_code", exchange)
    monkeypatch.setattr(
        google_oauth,
        "fetch_identity",
        lambda *, access_token: {
            "sub": "fictional-sub",
            "email": "staff@example.invalid",
            "email_verified": True,
        },
    )
    callback = staff_client.get(
        "/api/v1/google-calendar/oauth/callback",
        {"state": query["state"][0], "code": "fictional-code"},
    )
    assert callback.status_code == 302
    assert callback["Location"] == "/#agenda"
    assert seen[0][0] == "fictional-code"
    assert len(seen[0][1]) >= 43
    assert GoogleCalendarConnection.objects.get(user=staff).refresh_token == "fictional-refresh"
    assert "fictional" not in callback["Location"]


@pytest.mark.django_db
def test_invalid_or_replayed_state_never_exchanges_code(staff_client, live_google, monkeypatch):
    _, query = start(staff_client)
    called = []
    monkeypatch.setattr(google_oauth, "exchange_code", lambda **kwargs: called.append(kwargs))
    bad = staff_client.get(
        "/api/v1/google-calendar/oauth/callback",
        {"state": "forged", "code": "fictional-code"},
    )
    replay = staff_client.get(
        "/api/v1/google-calendar/oauth/callback",
        {"state": query["state"][0], "code": "fictional-code"},
    )
    assert bad["Location"] == "/?google_calendar=invalid_state#agenda"
    assert replay["Location"] == "/?google_calendar=invalid_state#agenda"
    assert called == []
    assert not GoogleCalendarConnection.objects.exists()


@pytest.mark.django_db
def test_malformed_callback_query_uses_safe_redirect(staff_client, live_google, monkeypatch):
    _, query = start(staff_client)
    called = []
    monkeypatch.setattr(google_oauth, "exchange_code", lambda **kwargs: called.append(kwargs))
    callback = staff_client.get(
        "/api/v1/google-calendar/oauth/callback",
        {"state": query["state"][0], "code": "x" * 5000},
    )
    assert callback["Location"] == "/?google_calendar=invalid_state#agenda"
    assert called == []


@pytest.mark.django_db
def test_denial_and_missing_refresh_grant_are_actionable(staff_client, live_google, monkeypatch):
    _, query = start(staff_client)
    denied = staff_client.get(
        "/api/v1/google-calendar/oauth/callback",
        {"state": query["state"][0], "error": "access_denied"},
    )
    assert denied["Location"] == "/?google_calendar=denied#agenda"
    _, query = start(staff_client)
    monkeypatch.setattr(
        google_oauth,
        "exchange_code",
        lambda **kwargs: {"access_token": "fictional-access", "scope": query["scope"][0]},
    )
    missing = staff_client.get(
        "/api/v1/google-calendar/oauth/callback",
        {"state": query["state"][0], "code": "fictional-code"},
    )
    assert missing["Location"] == "/?google_calendar=offline_access_missing#agenda"
    assert not GoogleCalendarConnection.objects.exists()


@pytest.mark.django_db
def test_google_canonical_email_scope_is_accepted(staff, staff_client, live_google, monkeypatch):
    _, query = start(staff_client)
    returned_scopes = query["scope"][0].replace(
        "email", "https://www.googleapis.com/auth/userinfo.email", 1
    )
    monkeypatch.setattr(
        google_oauth,
        "exchange_code",
        lambda **kwargs: {
            "access_token": "fictional-access",
            "refresh_token": "fictional-refresh",
            "scope": returned_scopes,
        },
    )
    monkeypatch.setattr(
        google_oauth,
        "fetch_identity",
        lambda **kwargs: {
            "sub": "fictional-sub",
            "email": "staff@example.invalid",
            "email_verified": True,
        },
    )
    callback = staff_client.get(
        "/api/v1/google-calendar/oauth/callback",
        {"state": query["state"][0], "code": "fictional-code"},
    )
    assert callback["Location"] == "/#agenda"
    assert GoogleCalendarConnection.objects.filter(user=staff).exists()


@pytest.mark.django_db
def test_partial_calendar_consent_reports_missing_permissions(
    staff_client, live_google, monkeypatch
):
    _, query = start(staff_client)
    monkeypatch.setattr(
        google_oauth,
        "exchange_code",
        lambda **kwargs: {
            "access_token": "fictional-access",
            "refresh_token": "fictional-refresh",
            "scope": "openid email https://www.googleapis.com/auth/calendar.events",
        },
    )
    callback = staff_client.get(
        "/api/v1/google-calendar/oauth/callback",
        {"state": query["state"][0], "code": "fictional-code"},
    )
    assert callback["Location"] == "/?google_calendar=permissions_missing#agenda"
    assert not GoogleCalendarConnection.objects.exists()


@pytest.mark.django_db
def test_another_login_cannot_finish_original_staff_flow(staff, staff_client, live_google):
    _, query = start(staff_client)
    other = get_user_model().objects.create_user(username="outro")
    staff_client.force_login(other)
    callback = staff_client.get(
        "/api/v1/google-calendar/oauth/callback",
        {"state": query["state"][0], "code": "fictional-code"},
    )
    assert callback["Location"] == "/?google_calendar=invalid_state#agenda"
    assert not GoogleCalendarConnection.objects.exists()


@pytest.mark.django_db
def test_start_refuses_missing_configuration_and_demo(staff_client, settings):
    settings.INTEGRATIONS = "live"
    settings.GOOGLE_CLIENT_ID = ""
    settings.GOOGLE_CLIENT_SECRET = ""
    settings.GOOGLE_REDIRECT_URI = ""
    response = staff_client.post(
        "/api/v1/google-calendar/oauth/start", content_type="application/json"
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "calendar_oauth_not_configured"
    settings.INTEGRATIONS = "fake"
    assert (
        staff_client.post(
            "/api/v1/google-calendar/oauth/start", content_type="application/json"
        ).status_code
        == 400
    )


@pytest.mark.django_db
def test_temporary_token_failure_has_distinct_callback_result(
    staff_client, live_google, monkeypatch
):
    _, query = start(staff_client)

    def unavailable(**kwargs):
        raise ProviderUnavailable()

    monkeypatch.setattr(google_oauth, "exchange_code", unavailable)
    callback = staff_client.get(
        "/api/v1/google-calendar/oauth/callback",
        {"state": query["state"][0], "code": "fictional-code"},
    )
    assert callback["Location"] == "/?google_calendar=temporarily_unavailable#agenda"


@pytest.mark.django_db
def test_temporary_identity_failure_has_distinct_callback_result(
    staff_client, live_google, monkeypatch
):
    _, query = start(staff_client)
    monkeypatch.setattr(
        google_oauth,
        "exchange_code",
        lambda **kwargs: {
            "access_token": "fictional-access",
            "refresh_token": "fictional-refresh",
            "scope": query["scope"][0],
        },
    )

    monkeypatch.setattr(
        google_oauth,
        "_exchange",
        lambda host, method, path, headers, body: (503, {}),
    )
    callback = staff_client.get(
        "/api/v1/google-calendar/oauth/callback",
        {"state": query["state"][0], "code": "fictional-code"},
    )
    assert callback["Location"] == "/?google_calendar=temporarily_unavailable#agenda"
