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


def test_list_endpoints_document_their_pagination(staff_client):
    schema = staff_client.get(
        "/api/v1/schema", HTTP_ACCEPT="application/vnd.oai.openapi+json"
    ).json()

    for path in ["/api/v1/contacts", "/api/v1/duplicates", "/api/v1/follow-ups"]:
        names = {p["name"] for p in schema["paths"][path]["get"]["parameters"]}
        assert {"page", "page_size"} <= names, path
        response = schema["paths"][path]["get"]["responses"]["200"]["content"]["application/json"]
        component = response["schema"]["$ref"].rsplit("/", 1)[1]
        assert "results" in schema["components"]["schemas"][component]["properties"], path
