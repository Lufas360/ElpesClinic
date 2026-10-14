import pytest

pytestmark = pytest.mark.django_db

PATHS = ["/api/v1/schema", "/api/v1/docs"]


@pytest.mark.parametrize("path", PATHS)
def test_the_api_contract_needs_sign_in_and_says_so_in_json(client, path):
    response = client.get(path)

    assert response.status_code == 401
    assert response["Content-Type"] == "application/json"
    assert response.json()["error"]["code"] == "not_authenticated"


@pytest.mark.parametrize("path", PATHS)
def test_signed_in_staff_can_read_the_api_contract(staff_client, path):
    assert staff_client.get(path).status_code == 200
