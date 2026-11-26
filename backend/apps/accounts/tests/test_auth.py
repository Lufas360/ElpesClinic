import pytest
from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from django.core.cache import cache
from django.test import Client

from apps.accounts.api.views import CsrfThrottle, LoginThrottle
from apps.core.models import AuditEvent

pytestmark = pytest.mark.django_db
CSRF_URL = "/api/v1/auth/csrf"
LOGIN_URL = "/api/v1/auth/login"
LOGOUT_URL = "/api/v1/auth/logout"
REVOKE_URL = "/api/v1/auth/sessions/revoke"
PASSWORD = "fictional-strong-pass-9283!"


@pytest.fixture(autouse=True)
def fresh_throttle():
    cache.clear()


def create_account(
    *, username: str, role: str = "STAFF", is_active: bool = True, password=PASSWORD
):
    User = get_user_model()
    user = User.objects.create_user(
        username=username,
        display_name=f"Conta {username}",
        role=role,
        is_active=is_active,
        password=password,
    )
    return user


def post_json(client: Client, url: str, body: dict | None = None, **extra):
    return client.post(url, body or {}, content_type="application/json", **extra)


def test_csrf_endpoint_is_public_and_issues_csrf_cookie(client):
    response = client.get(CSRF_URL)

    assert response.status_code == 200
    assert response.json() == {"csrf": True}
    assert "csrftoken" in response.cookies


@pytest.mark.parametrize("role", ["STAFF", "ADMIN"])
def test_staff_and_admin_can_sign_in_and_reach_me(client, role):
    user = create_account(username=f"user_{role.lower()}", role=role)

    response = post_json(client, LOGIN_URL, {"username": user.username, "password": PASSWORD})

    assert response.status_code == 200
    assert response.json() == {
        "id": str(user.id),
        "username": user.username,
        "display_name": user.display_name,
        "role": role,
    }
    me = client.get("/api/v1/me")
    assert me.status_code == 200
    assert me.json()["id"] == str(user.id)


def test_sign_in_rotates_and_flushes_anonymous_and_same_user_sessions(client):
    user = create_account(username="rececao_fix")
    session = client.session
    session["prefill"] = "attacker-supplied"
    session.save()
    anonymous_key = client.cookies["sessionid"].value

    first = post_json(client, LOGIN_URL, {"username": user.username, "password": PASSWORD})

    assert first.status_code == 200
    first_key = client.cookies["sessionid"].value
    assert first_key and first_key != anonymous_key
    assert not Session.objects.filter(session_key=anonymous_key).exists()
    assert "prefill" not in client.session

    # Re-authenticating with an existing valid session cookie for the same user also rotates it.
    second = post_json(client, LOGIN_URL, {"username": user.username, "password": PASSWORD})

    assert second.status_code == 200
    second_key = client.cookies["sessionid"].value
    assert second_key and second_key != first_key
    assert not Session.objects.filter(session_key=first_key).exists()
    replay_first = Client()
    replay_first.cookies["sessionid"] = first_key
    assert replay_first.get("/api/v1/me").status_code == 401


def test_sign_in_refuses_unknown_wrong_unusable_and_inactive_uniformly(client):
    active = create_account(username="ativa")
    inactive = create_account(username="inativa", is_active=False)
    unusable = create_account(username="sem_password", password=None)
    assert not unusable.has_usable_password()

    attempts = [
        ("inexistente", PASSWORD),
        (active.username, "wrong-password-123"),
        (inactive.username, PASSWORD),
        (unusable.username, PASSWORD),
    ]
    bodies = []
    for username, password in attempts:
        response = post_json(client, LOGIN_URL, {"username": username, "password": password})
        assert response.status_code == 401
        body = response.json()
        assert body["error"]["code"] == "invalid_credentials"
        assert PASSWORD not in response.content.decode()
        bodies.append(body)

    assert len({str(body) for body in bodies}) == 1
    assert client.get("/api/v1/me").status_code == 401


@pytest.mark.parametrize(
    "body", [{}, {"username": "ana"}, {"password": PASSWORD}, {"username": "", "password": ""}]
)
def test_sign_in_validates_required_fields(client, body):
    response = post_json(client, LOGIN_URL, body)

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "validation_error"


def test_login_and_logout_enforce_csrf_in_json_format():
    user = create_account(username="csrf_user")
    csrf_client = Client(enforce_csrf_checks=True)

    missing_csrf_login = post_json(
        csrf_client, LOGIN_URL, {"username": user.username, "password": PASSWORD}
    )
    assert missing_csrf_login.status_code == 403
    assert missing_csrf_login["Content-Type"] == "application/json"
    assert missing_csrf_login.json()["error"]["code"] == "permission_denied"

    csrf_response = csrf_client.get(CSRF_URL)
    token = csrf_response.cookies["csrftoken"].value

    login_response = post_json(
        csrf_client,
        LOGIN_URL,
        {"username": user.username, "password": PASSWORD},
        HTTP_X_CSRFTOKEN=token,
    )
    assert login_response.status_code == 200
    rotated_token = login_response.cookies["csrftoken"].value
    assert rotated_token and rotated_token != token

    missing_csrf_logout = post_json(csrf_client, LOGOUT_URL)
    assert missing_csrf_logout.status_code == 403
    assert missing_csrf_logout.json()["error"]["code"] == "permission_denied"

    logout_response = post_json(csrf_client, LOGOUT_URL, HTTP_X_CSRFTOKEN=rotated_token)
    assert logout_response.status_code == 200
    assert logout_response.json() == {"signed_out": True}


def test_login_is_rate_limited_and_ignores_forged_forwarded_for(client, monkeypatch):
    monkeypatch.setattr(LoginThrottle, "THROTTLE_RATES", {"login": "2/minute"})

    codes = [
        post_json(client, LOGIN_URL, {"username": "x", "password": "y"}).status_code
        for _ in range(2)
    ]
    forged = post_json(
        client,
        LOGIN_URL,
        {"username": "x", "password": "y"},
        HTTP_X_FORWARDED_FOR="198.51.100.42",
    )

    assert codes == [401, 401]
    assert forged.status_code == 429
    assert forged.json()["error"]["code"] == "rate_limited"


def test_csrf_bootstrap_is_rate_limited(client, monkeypatch):
    monkeypatch.setattr(CsrfThrottle, "THROTTLE_RATES", {"auth_csrf": "2/minute"})

    codes = [client.get(CSRF_URL).status_code for _ in range(3)]

    assert codes[:2] == [200, 200]
    assert codes[2] == 429


def test_revoke_own_sessions_requires_sign_in_and_csrf():
    user = create_account(username="revoke_csrf")
    csrf_client = Client(enforce_csrf_checks=True)

    assert post_json(csrf_client, REVOKE_URL).status_code == 401

    token = csrf_client.get(CSRF_URL).cookies["csrftoken"].value
    login_response = post_json(
        csrf_client,
        LOGIN_URL,
        {"username": user.username, "password": PASSWORD},
        HTTP_X_CSRFTOKEN=token,
    )
    assert login_response.status_code == 200

    missing_csrf = post_json(csrf_client, REVOKE_URL)
    assert missing_csrf.status_code == 403
    assert missing_csrf.json()["error"]["code"] == "permission_denied"

    rotated = login_response.cookies["csrftoken"].value
    revoked = post_json(csrf_client, REVOKE_URL, HTTP_X_CSRFTOKEN=rotated)
    assert revoked.status_code == 200
    assert revoked.json() == {"revoked": True}


def test_logout_flushes_session_and_replayed_cookie_is_rejected(client):
    user = create_account(username="logout_user")
    assert (
        post_json(client, LOGIN_URL, {"username": user.username, "password": PASSWORD}).status_code
        == 200
    )
    captured_session_id = client.cookies["sessionid"].value
    assert Session.objects.filter(session_key=captured_session_id).exists()

    response = post_json(client, LOGOUT_URL)

    assert response.status_code == 200
    assert response.json() == {"signed_out": True}
    assert not Session.objects.filter(session_key=captured_session_id).exists()
    assert client.get("/api/v1/me").status_code == 401

    replay = Client()
    replay.cookies["sessionid"] = captured_session_id
    replayed = replay.get("/api/v1/me")
    assert replayed.status_code == 401
    assert replayed.json()["error"]["code"] == "not_authenticated"


def test_logout_requires_sign_in(client):
    response = post_json(client, LOGOUT_URL)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"


def test_revoke_own_sessions_invalidates_every_active_device_and_is_audited():
    user = create_account(username="multi_device")
    device_a, device_b = Client(), Client()
    for device in (device_a, device_b):
        assert (
            post_json(
                device, LOGIN_URL, {"username": user.username, "password": PASSWORD}
            ).status_code
            == 200
        )
    cookie_b = device_b.cookies["sessionid"].value

    response = post_json(device_a, REVOKE_URL)

    assert response.status_code == 200
    assert response.json() == {"revoked": True}
    assert device_a.get("/api/v1/me").status_code == 401
    assert device_b.get("/api/v1/me").status_code == 401
    replay_b = Client()
    replay_b.cookies["sessionid"] = cookie_b
    assert replay_b.get("/api/v1/me").status_code == 401

    event = AuditEvent.objects.get(entity_id=user.id, action=AuditEvent.Action.UPDATE)
    assert event.actor == user
    assert event.changes == {"sessions_revoked": [False, True]}
    assert str(user.session_nonce) not in str(event.changes)


def test_password_change_revokes_existing_sessions(client):
    user = create_account(username="pass_change")
    assert (
        post_json(client, LOGIN_URL, {"username": user.username, "password": PASSWORD}).status_code
        == 200
    )

    user.set_password("fictional-new-pass-7391!")
    user.save(update_fields=["password"])

    response = client.get("/api/v1/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"


def test_deleted_session_row_is_rejected(client):
    user = create_account(username="deleted_session")
    assert (
        post_json(client, LOGIN_URL, {"username": user.username, "password": PASSWORD}).status_code
        == 200
    )
    Session.objects.filter(session_key=client.cookies["sessionid"].value).delete()

    response = client.get("/api/v1/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"


def test_deactivated_user_session_is_rejected_even_if_reactivated_via_admin(client):
    from django.contrib.admin.sites import site

    user = create_account(username="deactivated_admin")
    assert (
        post_json(client, LOGIN_URL, {"username": user.username, "password": PASSWORD}).status_code
        == 200
    )
    captured_cookie = client.cookies["sessionid"].value

    class DummyForm:
        changed_data = ["is_active"]

    user.is_active = False
    site._registry[get_user_model()].save_model(None, user, DummyForm(), change=True)
    assert client.get("/api/v1/me").status_code == 401

    user.refresh_from_db()
    user.is_active = True
    user.save(update_fields=["is_active"])

    replay = Client()
    replay.cookies["sessionid"] = captured_cookie
    response = replay.get("/api/v1/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"


def test_staff_user_cannot_be_deleted_directly():
    user = create_account(username="no_delete")

    with pytest.raises(ValueError, match="deactivate"):
        user.delete()
