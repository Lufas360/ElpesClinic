import logging

import pytest
from django.contrib.auth import get_user_model

pytestmark = [pytest.mark.urls("apps.core.tests.error_urls"), pytest.mark.django_db]


def test_signed_out_request_gets_401_in_the_shared_format(client):
    response = client.post("/echo", {"name": "Ana"}, content_type="application/json")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"


def test_public_endpoint_needs_no_session(client):
    assert client.get("/public").json() == {"ok": True}


def test_invalid_fields_return_per_field_details(staff_client):
    response = staff_client.post("/echo", {}, content_type="application/json")

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert "name" in error["details"]


@pytest.mark.parametrize("body", ["{not json", "[1, 2"])
def test_malformed_json_is_400_invalid_request(staff_client, body):
    response = staff_client.post("/echo", body, content_type="application/json")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_request"


def test_non_object_json_is_a_validation_error_not_a_crash(staff_client):
    response = staff_client.post("/echo", "[]", content_type="application/json")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "validation_error"


def test_wrong_method_is_405(staff_client):
    assert staff_client.get("/echo").json()["error"]["code"] == "method_not_allowed"


def test_unexpected_error_hides_details_from_client_and_logs(staff_client, caplog):
    with caplog.at_level(logging.ERROR, logger="apps.api"):
        response = staff_client.get("/fails/boom")

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "server_error"
    assert "351" not in response.content.decode()
    assert "RuntimeError" in caplog.text
    assert "351" not in caplog.text


def test_unbuilt_operation_is_501(staff_client):
    response = staff_client.get("/fails/todo")

    assert response.status_code == 501
    assert response.json()["error"]["code"] == "not_implemented"


def test_conflict_is_409(staff_client):
    assert staff_client.get("/fails/conflict").status_code == 409


def test_domain_error_carries_its_own_code(staff_client):
    response = staff_client.get("/fails/rule")

    assert response.status_code == 400
    assert response.json()["error"] == {
        "code": "stage_locked",
        "message": "Etapa bloqueada.",
        "details": {},
    }


def test_logged_failure_names_the_place_but_not_the_source_line(staff_client, caplog):
    with caplog.at_level(logging.ERROR, logger="apps.api"):
        response = staff_client.get("/leaky")

    assert response.status_code == 500
    assert "error_urls.py" in caplog.text and "in get" in caplog.text
    assert "ana@exemplo.pt" not in caplog.text
    assert "ana@exemplo.pt" not in response.content.decode()


@pytest.mark.parametrize(("role", "status"), [(None, 401), ("STAFF", 403), ("ADMIN", 200)])
def test_admin_only_routes_refuse_staff_and_accept_admins(client, role, status):
    if role:
        client.force_login(get_user_model().objects.create_user(username="u", role=role))

    assert client.get("/admin-only").status_code == status


def test_domain_error_code_can_also_be_passed_as_an_argument(staff_client):
    assert staff_client.get("/fails/coded").json()["error"]["code"] == "stage_locked"


@pytest.mark.urls("config.urls")
def test_unknown_api_urls_answer_in_the_shared_format(client):
    response = client.get("/api/v1/no-such-thing")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
