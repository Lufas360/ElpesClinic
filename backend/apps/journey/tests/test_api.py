import pytest

from apps.journey.models import ClinicService, Note

pytestmark = pytest.mark.django_db


def test_services_list_only_active_ones(staff_client):
    ClinicService.objects.create(code="avaliacao", label="Consulta de avaliação")
    ClinicService.objects.create(code="antigo", label="Antigo", is_active=False)

    assert [s["code"] for s in staff_client.get("/api/v1/services").json()] == ["avaliacao"]


def test_withdrawing_requires_a_reason(staff_client, contact):
    response = staff_client.post(
        f"/api/v1/journey/cards/{contact.journey_card.id}/move",
        {"to_stage": "DESISTIU", "version": 1},
        content_type="application/json",
    )

    assert response.status_code == 400
    assert "reason" in response.json()["error"]["details"]


def test_unknown_stage_is_rejected(staff_client, contact):
    response = staff_client.post(
        f"/api/v1/journey/cards/{contact.journey_card.id}/move",
        {"to_stage": "GANHO", "version": 1},
        content_type="application/json",
    )

    assert response.status_code == 400


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("get", "/api/v1/journey/board", None),
        ("post", "/api/v1/journey/cards/{card}/move", {"to_stage": "PENDENCIA", "version": 1}),
        ("get", "/api/v1/follow-ups", None),
        ("post", "/api/v1/contacts/{contact}/notes", {"body": "Ligar amanhã"}),
    ],
)
def test_unbuilt_journey_operations_answer_501(staff_client, contact, method, path, body):
    url = path.format(card=contact.journey_card.id, contact=contact.id)

    assert (
        getattr(staff_client, method)(url, body, content_type="application/json").status_code == 501
    )


def test_journey_requires_sign_in(client):
    assert client.get("/api/v1/journey/board").status_code == 401


def test_notes_list_shows_the_decrypted_body_in_a_paginated_page(staff_client, contact, staff):
    Note.objects.create(contact=contact, author=staff, body="Prefere ser contactada à tarde")

    page = staff_client.get(f"/api/v1/contacts/{contact.id}/notes").json()

    assert page["count"] == 1
    assert page["results"][0]["body"] == "Prefere ser contactada à tarde"


def test_changing_the_owner_reaches_its_service_and_is_501_until_built(
    staff_client, contact, staff
):
    response = staff_client.patch(
        f"/api/v1/journey/cards/{contact.journey_card.id}",
        {"version": 1, "owner": str(staff.id)},
        content_type="application/json",
    )

    assert response.status_code == 501


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"owner": None}, "version"),
        ({"version": 1}, "non_field_errors"),
        ({"version": 1, "owner": "00000000-0000-4000-8000-000000000000"}, "owner"),
    ],
)
def test_card_updates_need_a_version_and_exactly_one_known_change(
    staff_client, contact, body, field
):
    response = staff_client.patch(
        f"/api/v1/journey/cards/{contact.journey_card.id}", body, content_type="application/json"
    )

    assert response.status_code == 400
    assert field in response.json()["error"]["details"]


@pytest.mark.parametrize(
    "path", ["/api/v1/journey/board?owner=nope", "/api/v1/follow-ups?owner=nope"]
)
def test_malformed_filters_are_400_not_500(staff_client, path):
    response = staff_client.get(path)

    assert response.status_code == 400
    assert "owner" in response.json()["error"]["details"]


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/api/v1/journey/cards/{id}/history"),
        ("get", "/api/v1/contacts/{id}/notes"),
        ("post", "/api/v1/contacts/{id}/notes"),
    ],
)
def test_unknown_cards_and_contacts_are_404(staff_client, method, path):
    url = path.format(id="00000000-0000-4000-8000-000000000000")

    response = getattr(staff_client, method)(url, {"body": "x"}, content_type="application/json")

    assert response.status_code == 404
