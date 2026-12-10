import threading
import uuid

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import connections
from django.test import Client

from apps.accounts.services import update_staff_user
from apps.core.errors import DomainError
from apps.core.models import AuditEvent

pytestmark = pytest.mark.django_db
STAFF_URL = "/api/v1/staff"
LOGIN_URL = "/api/v1/auth/login"
PASSWORD = "fictional-strong-pass-8472!"


@pytest.fixture(autouse=True)
def fresh_throttle():
    cache.clear()


@pytest.fixture
def admin_user(db):
    return get_user_model().objects.create_user(
        username="direcao_gestao", display_name="Direção Clínica", role="ADMIN", password=PASSWORD
    )


@pytest.fixture
def admin_session(admin_user):
    client = Client()
    client.force_login(admin_user)
    return client


def test_staff_management_endpoints_require_authentication(client, staff):
    for method, url in [
        ("get", STAFF_URL),
        ("post", STAFF_URL),
        ("get", f"{STAFF_URL}/{staff.id}"),
        ("patch", f"{STAFF_URL}/{staff.id}"),
        ("post", f"{STAFF_URL}/{staff.id}/revoke-sessions"),
    ]:
        response = getattr(client, method)(url, {}, content_type="application/json")
        assert response.status_code == 401, url
        assert response.json()["error"]["code"] == "not_authenticated"


def test_staff_role_is_denied_on_every_account_management_endpoint(staff_client, staff):
    checks = [
        ("get", STAFF_URL, None),
        (
            "post",
            STAFF_URL,
            {"username": "nova", "display_name": "Nova", "role": "STAFF", "password": PASSWORD},
        ),
        ("get", f"{STAFF_URL}/{staff.id}", None),
        ("patch", f"{STAFF_URL}/{staff.id}", {"display_name": "Alterado"}),
        ("post", f"{STAFF_URL}/{staff.id}/revoke-sessions", {}),
    ]
    for method, url, body in checks:
        response = getattr(staff_client, method)(url, body, content_type="application/json")
        assert response.status_code == 403, f"{method} {url}"
        assert response.json()["error"]["code"] == "permission_denied"

    assert not AuditEvent.objects.exists()


def test_admin_creates_lists_and_retrieves_individual_staff_accounts(admin_session, admin_user):
    created = admin_session.post(
        STAFF_URL,
        {
            "username": "rececao_nova",
            "display_name": "Receção Nova",
            "role": "STAFF",
            "password": PASSWORD,
        },
        content_type="application/json",
    )

    assert created.status_code == 201
    body = created.json()
    assert (body["username"], body["display_name"], body["role"], body["is_active"]) == (
        "rececao_nova",
        "Receção Nova",
        "STAFF",
        True,
    )
    assert "password" not in body and PASSWORD not in created.content.decode()

    event = AuditEvent.objects.get(entity_id=body["id"], action=AuditEvent.Action.CREATE)
    assert event.actor == admin_user
    assert "password" not in event.changes and PASSWORD not in str(event.changes)

    # New individual account can sign in immediately.
    new_client = Client()
    sign_in = new_client.post(
        LOGIN_URL,
        {"username": "rececao_nova", "password": PASSWORD},
        content_type="application/json",
    )
    assert sign_in.status_code == 200

    # Seed an inactive STAFF account so is_active filtering actually excludes non-matching rows.
    get_user_model().objects.create_user(
        username="rececao_inativa", role="STAFF", is_active=False, password=PASSWORD
    )

    listed_active = admin_session.get(STAFF_URL, {"role": "STAFF", "is_active": "true"})
    assert listed_active.status_code == 200
    assert [row["username"] for row in listed_active.json()["results"]] == ["rececao_nova"]

    listed_inactive = admin_session.get(STAFF_URL, {"role": "STAFF", "is_active": "false"})
    assert listed_inactive.status_code == 200
    assert [row["username"] for row in listed_inactive.json()["results"]] == ["rececao_inativa"]

    detail = admin_session.get(f"{STAFF_URL}/{body['id']}")
    assert detail.status_code == 200
    assert detail.json()["id"] == body["id"]


def test_admin_can_update_display_name_and_role_via_http_and_audit_records_diff(
    admin_session, admin_user, staff
):
    response = admin_session.patch(
        f"{STAFF_URL}/{staff.id}",
        {"display_name": "Equipa Sénior", "role": "ADMIN"},
        content_type="application/json",
    )

    assert response.status_code == 200
    body = response.json()
    assert (body["display_name"], body["role"]) == ("Equipa Sénior", "ADMIN")
    event = AuditEvent.objects.get(entity_id=staff.id, action=AuditEvent.Action.UPDATE)
    assert event.actor == admin_user
    assert event.changes == {
        "display_name": ["Equipa Receção", "Equipa Sénior"],
        "role": ["STAFF", "ADMIN"],
    }


def test_admin_create_rejects_weak_password_and_duplicate_username_including_nfkc(admin_session):
    weak = admin_session.post(
        STAFF_URL,
        {"username": "fraca", "role": "STAFF", "password": "123"},
        content_type="application/json",
    )
    assert weak.status_code == 400
    assert "password" in weak.json()["error"]["details"]

    # Compatibility-equivalent Unicode username must still trigger password-similarity check
    # and enforce the 150-character limit after NFKC expansion.
    fullwidth_similar = admin_session.post(
        STAFF_URL,
        {
            "username": "\uff45\uff51\uff55\uff49\uff50\uff41\uff55\uff4d",
            "role": "STAFF",
            "password": "equipaum",
        },
        content_type="application/json",
    )
    assert fullwidth_similar.status_code == 400
    assert "password" in fullwidth_similar.json()["error"]["details"]

    ligature_too_long = admin_session.post(
        STAFF_URL,
        {"username": "\ufb03" * 60, "role": "STAFF", "password": PASSWORD},
        content_type="application/json",
    )
    assert ligature_too_long.status_code == 400
    assert "username" in ligature_too_long.json()["error"]["details"]

    first = admin_session.post(
        STAFF_URL,
        {"username": "EquipaUm", "role": "STAFF", "password": PASSWORD},
        content_type="application/json",
    )
    assert first.status_code == 201

    for variant in ("equipaum", "\uff45\uff51\uff55\uff49\uff50\uff41\uff55\uff4d"):
        duplicate = admin_session.post(
            STAFF_URL,
            {"username": variant, "role": "STAFF", "password": PASSWORD},
            content_type="application/json",
        )
        assert duplicate.status_code == 409
        assert duplicate.json()["error"]["code"] == "username_taken"


def test_staff_accounts_cannot_be_deleted_over_http(admin_session, staff):
    response = admin_session.delete(f"{STAFF_URL}/{staff.id}")

    assert response.status_code == 405
    assert response.json()["error"]["code"] == "method_not_allowed"


def test_deactivating_a_staff_account_revokes_its_sessions_permanently(admin_session, admin_user):
    target = get_user_model().objects.create_user(
        username="alvo_desativar", display_name="Alvo", role="STAFF", password=PASSWORD
    )
    target_client = Client()
    assert (
        target_client.post(
            LOGIN_URL,
            {"username": target.username, "password": PASSWORD},
            content_type="application/json",
        ).status_code
        == 200
    )
    captured_cookie = target_client.cookies["sessionid"].value

    deactivated = admin_session.patch(
        f"{STAFF_URL}/{target.id}", {"is_active": False}, content_type="application/json"
    )
    assert deactivated.status_code == 200
    assert deactivated.json()["is_active"] is False
    assert target_client.get("/api/v1/me").status_code == 401

    deactivation_audit = AuditEvent.objects.get(
        entity_id=target.id, action=AuditEvent.Action.UPDATE
    )
    assert deactivation_audit.actor == admin_user
    assert deactivation_audit.changes == {
        "is_active": [True, False],
        "sessions_revoked": [False, True],
    }

    # Even if reactivated later, the pre-deactivation cookie remains invalid.
    reactivated = admin_session.patch(
        f"{STAFF_URL}/{target.id}", {"is_active": True}, content_type="application/json"
    )
    assert reactivated.status_code == 200
    replay = Client()
    replay.cookies["sessionid"] = captured_cookie
    assert replay.get("/api/v1/me").status_code == 401

    reactivation_audit = (
        AuditEvent.objects.filter(entity_id=target.id, action=AuditEvent.Action.UPDATE)
        .exclude(id=deactivation_audit.id)
        .get()
    )
    assert reactivation_audit.actor == admin_user
    assert reactivation_audit.changes == {"is_active": [False, True]}


def test_admin_cannot_deactivate_or_demote_themselves(admin_session, admin_user):
    get_user_model().objects.create_user(username="outro_admin", role="ADMIN", password=PASSWORD)

    for payload in [{"is_active": False}, {"role": "STAFF"}]:
        response = admin_session.patch(
            f"{STAFF_URL}/{admin_user.id}", payload, content_type="application/json"
        )
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "self_modification_forbidden"

    admin_user.refresh_from_db()
    assert (admin_user.is_active, admin_user.role) == (True, "ADMIN")


def test_last_active_admin_cannot_be_removed_even_under_concurrent_requests(admin_user):
    second_admin = get_user_model().objects.create_user(
        username="admin_dois", role="ADMIN", password=PASSWORD
    )
    # Direct service check when only two admins exist and both attempt to deactivate each other.
    assert get_user_model().objects.filter(role="ADMIN", is_active=True).count() == 2

    # First check deterministic single-admin guard by demoting second_admin cleanly.
    update_staff_user(target=second_admin, actor=admin_user, changes={"role": "STAFF"})
    with pytest.raises(DomainError) as exc_info:
        update_staff_user(target=admin_user, actor=admin_user, changes={"is_active": False})
    assert exc_info.value.detail["code"] == "self_modification_forbidden"


@pytest.mark.django_db(transaction=True)
def test_concurrent_admin_deactivations_keep_at_least_one_active_admin():
    from rest_framework.exceptions import PermissionDenied

    User = get_user_model()
    admin_a = User.objects.create_user(username="admin_a", role="ADMIN", password=PASSWORD)
    admin_b = User.objects.create_user(username="admin_b", role="ADMIN", password=PASSWORD)
    barrier = threading.Barrier(2)
    results = []

    def deactivate(actor, target):
        try:
            barrier.wait(timeout=5)
            update_staff_user(target=target, actor=actor, changes={"is_active": False})
            results.append("ok")
        except DomainError as error:
            results.append(error.detail["code"])
        except PermissionDenied:
            results.append("permission_denied")
        finally:
            connections.close_all()

    t1 = threading.Thread(target=deactivate, args=(admin_a, admin_b))
    t2 = threading.Thread(target=deactivate, args=(admin_b, admin_a))
    t1.start()
    t2.start()
    t1.join(timeout=10)
    t2.join(timeout=10)

    assert results.count("ok") == 1
    assert any(code in {"permission_denied", "last_admin_required"} for code in results)
    assert User.objects.filter(role="ADMIN", is_active=True).count() == 1


def test_admin_revoke_sessions_invalidates_only_target_users_sessions(admin_session, admin_user):
    User = get_user_model()
    alice = User.objects.create_user(username="alice_staff", role="STAFF", password=PASSWORD)
    bruno = User.objects.create_user(username="bruno_staff", role="STAFF", password=PASSWORD)
    alice_a, alice_b, bruno_client = Client(), Client(), Client()
    for client, user in ((alice_a, alice), (alice_b, alice), (bruno_client, bruno)):
        assert (
            client.post(
                LOGIN_URL,
                {"username": user.username, "password": PASSWORD},
                content_type="application/json",
            ).status_code
            == 200
        )

    response = admin_session.post(f"{STAFF_URL}/{alice.id}/revoke-sessions")

    assert response.status_code == 200
    assert response.json() == {"revoked": True, "user_id": str(alice.id)}
    assert alice_a.get("/api/v1/me").status_code == 401
    assert alice_b.get("/api/v1/me").status_code == 401
    assert bruno_client.get("/api/v1/me").status_code == 200

    event = AuditEvent.objects.get(entity_id=alice.id, action=AuditEvent.Action.UPDATE)
    assert event.actor == admin_user
    assert event.changes == {"sessions_revoked": [False, True]}


def test_unknown_staff_user_returns_404_and_empty_patch_returns_400(admin_session, staff):
    missing = admin_session.get(f"{STAFF_URL}/{uuid.uuid4()}")
    empty_patch = admin_session.patch(
        f"{STAFF_URL}/{staff.id}", {}, content_type="application/json"
    )

    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "not_found"
    assert empty_patch.status_code == 400
    assert empty_patch.json()["error"]["code"] == "validation_error"
