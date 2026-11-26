"""Cross-app SEC-01 acceptance tests: server-side RBAC, role demotion, and revoked sessions."""

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client

from apps.accounts.services import revoke_user_sessions, update_staff_user
from apps.core.models import AuditEvent

pytestmark = pytest.mark.django_db
LOGIN_URL = "/api/v1/auth/login"
LOGOUT_URL = "/api/v1/auth/logout"
PASSWORD = "fictional-strong-pass-5194!"


@pytest.fixture(autouse=True)
def fresh_throttle():
    cache.clear()


def sign_in(*, username: str, role: str) -> tuple[object, Client]:
    user = get_user_model().objects.create_user(
        username=username, display_name=f"Conta {username}", role=role, password=PASSWORD
    )
    client = Client()
    response = client.post(
        LOGIN_URL,
        {"username": user.username, "password": PASSWORD},
        content_type="application/json",
    )
    assert response.status_code == 200
    return user, client


def test_staff_role_is_blocked_on_every_admin_only_endpoint(staff_client, staff, contact):
    admin_only_calls = [
        ("get", "/api/v1/staff", None),
        (
            "post",
            "/api/v1/staff",
            {"username": "x_staff", "role": "STAFF", "password": PASSWORD},
        ),
        ("get", f"/api/v1/staff/{staff.id}", None),
        ("patch", f"/api/v1/staff/{staff.id}", {"display_name": "Outro"}),
        ("post", f"/api/v1/staff/{staff.id}/revoke-sessions", {}),
        ("post", f"/api/v1/contacts/{contact.id}/citizen-card", {}),
        ("patch", f"/api/v1/contacts/{contact.id}", {"version": 1, "citizen_card": "00000000"}),
        ("patch", f"/api/v1/contacts/{contact.id}", {"version": 1, "address": "Rua Nova, 1"}),
        ("post", "/api/v1/contacts/export", {}),
        ("get", "/api/v1/audit-events", None),
    ]
    for method, url, body in admin_only_calls:
        response = getattr(staff_client, method)(url, body, content_type="application/json")
        assert response.status_code == 403, f"{method.upper()} {url}"
        assert response.json()["error"]["code"] == "permission_denied"

    assert not AuditEvent.objects.exists()


def test_demoting_an_active_admin_immediately_blocks_admin_routes_on_next_request(contact):
    _, director_client = sign_in(username="direcao_principal", role="ADMIN")
    demoted, demoted_client = sign_in(username="direcao_temp", role="ADMIN")

    assert demoted_client.get("/api/v1/audit-events").status_code == 200
    assert demoted_client.get("/api/v1/staff").status_code == 200

    demote_response = director_client.patch(
        f"/api/v1/staff/{demoted.id}", {"role": "STAFF"}, content_type="application/json"
    )
    assert demote_response.status_code == 200
    assert demote_response.json()["role"] == "STAFF"

    me = demoted_client.get("/api/v1/me")
    assert me.status_code == 200
    assert me.json()["role"] == "STAFF"
    for method, url in [
        ("get", "/api/v1/staff"),
        ("get", "/api/v1/audit-events"),
        ("post", "/api/v1/contacts/export"),
        ("post", f"/api/v1/contacts/{contact.id}/citizen-card"),
    ]:
        response = getattr(demoted_client, method)(url)
        assert response.status_code == 403, f"{method.upper()} {url}"
        assert response.json()["error"]["code"] == "permission_denied"


@pytest.mark.parametrize("revocation", ["logout", "admin_revoke", "deactivation"])
def test_revoked_session_cookie_is_rejected_across_every_protected_route_family(
    contact, revocation
):
    director = get_user_model().objects.create_user(
        username="direcao_revogacao", role="ADMIN", password=PASSWORD
    )
    user, active_client = sign_in(username=f"alvo_{revocation}", role="ADMIN")
    captured_cookie = active_client.cookies["sessionid"].value

    if revocation == "logout":
        assert active_client.post(LOGOUT_URL).status_code == 200
    elif revocation == "admin_revoke":
        revoke_user_sessions(target=user, actor=director)
    else:
        update_staff_user(target=user, actor=director, changes={"is_active": False})

    replay = Client()
    replay.cookies["sessionid"] = captured_cookie
    protected_routes = [
        ("get", "/api/v1/me"),
        ("get", "/api/v1/google-calendar/connection"),
        ("get", "/api/v1/staff"),
        ("get", f"/api/v1/contacts/{contact.id}"),
        ("post", "/api/v1/contacts/export"),
        ("get", "/api/v1/services"),
        ("get", "/api/v1/calendars"),
        ("get", "/api/v1/conversations"),
        ("get", "/api/v1/campaigns"),
        ("get", "/api/v1/audit-events"),
        ("get", "/api/v1/schema"),
        ("get", "/api/v1/docs"),
    ]
    for method, url in protected_routes:
        response = getattr(replay, method)(url)
        assert response.status_code == 401, f"{revocation}: {method.upper()} {url}"
        assert response.json()["error"]["code"] == "not_authenticated"


def test_audit_events_endpoint_is_admin_only_paginated_and_filterable(staff, contact):
    from apps.core.services import record_audit

    admin = get_user_model().objects.create_user(username="direcao", role="ADMIN")
    anonymous_client, staff_session, admin_session = Client(), Client(), Client()
    staff_session.force_login(staff)
    admin_session.force_login(admin)

    assert anonymous_client.get("/api/v1/audit-events").status_code == 401
    assert staff_session.get("/api/v1/audit-events").status_code == 403

    # Seed distinct events (system actor=None, staff actor, admin EXPORT) for filter/page tests.
    record_audit(actor=None, action=AuditEvent.Action.CREATE, entity=contact)
    record_audit(actor=staff, action=AuditEvent.Action.UPDATE, entity=contact)
    assert admin_session.post("/api/v1/contacts/export").status_code == 200

    all_page_1 = admin_session.get("/api/v1/audit-events", {"page": "1", "page_size": "2"})
    assert all_page_1.status_code == 200
    assert all_page_1.json()["count"] == 3
    assert len(all_page_1.json()["results"]) == 2
    assert all_page_1.json()["next"] is not None

    all_page_2 = admin_session.get("/api/v1/audit-events", {"page": "2", "page_size": "2"})
    assert all_page_2.status_code == 200
    assert len(all_page_2.json()["results"]) == 1

    by_action = admin_session.get("/api/v1/audit-events", {"action": AuditEvent.Action.EXPORT})
    assert by_action.status_code == 200
    assert by_action.json()["count"] == 1
    row = by_action.json()["results"][0]
    assert row["action"] == "EXPORT"
    assert row["actor_username"] == "direcao"
    assert row["changes"]["includes_citizen_card"] == [None, False]

    by_actor = admin_session.get("/api/v1/audit-events", {"actor": str(staff.id)})
    assert by_actor.status_code == 200
    assert by_actor.json()["count"] == 1
    assert by_actor.json()["results"][0]["actor"] == str(staff.id)

    by_entity = admin_session.get("/api/v1/audit-events", {"entity_type": "contacts.contact"})
    assert by_entity.status_code == 200
    assert by_entity.json()["count"] == 2
    system_rows = [item for item in by_entity.json()["results"] if item["actor"] is None]
    assert len(system_rows) == 1
    assert system_rows[0]["actor_username"] is None

    invalid_filter = admin_session.get("/api/v1/audit-events", {"action": "NOPE"})
    assert invalid_filter.status_code == 400
    assert "action" in invalid_filter.json()["error"]["details"]


def test_documented_public_endpoints_do_not_require_a_staff_session(client):
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/v1/auth/csrf").status_code == 200
    assert (
        client.post(
            LOGIN_URL, {"username": "x", "password": "y"}, content_type="application/json"
        ).json()["error"]["code"]
        == "invalid_credentials"
    )
    assert client.post("/api/v1/leads", {}, content_type="application/json").status_code == 400
