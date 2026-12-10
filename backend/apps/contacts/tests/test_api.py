import uuid

import pytest

pytestmark = pytest.mark.django_db


def test_every_contact_endpoint_requires_sign_in(client, contact):
    for method, path in [
        ("get", "/api/v1/contacts"),
        ("get", f"/api/v1/contacts/{contact.id}"),
        ("post", f"/api/v1/contacts/{contact.id}/citizen-card"),
        ("get", "/api/v1/duplicates"),
    ]:
        assert getattr(client, method)(path).status_code == 401, path


def test_contact_detail_never_includes_the_citizen_card(staff_client, contact):
    body = staff_client.get(f"/api/v1/contacts/{contact.id}").json()

    assert body["has_citizen_card"] is True
    assert "citizen_card" not in body
    assert body["phone"] == "+351910000001"


def test_contact_updates_require_the_version(staff_client, contact):
    response = staff_client.patch(
        f"/api/v1/contacts/{contact.id}", {"display_name": "Rui"}, content_type="application/json"
    )

    assert response.status_code == 400
    assert "version" in response.json()["error"]["details"]


def test_staff_cannot_set_the_citizen_card(staff_client, contact):
    response = staff_client.patch(
        f"/api/v1/contacts/{contact.id}",
        {"version": 1, "citizen_card": "00000000"},
        content_type="application/json",
    )

    assert response.status_code == 403


def test_staff_can_read_address_but_only_admins_may_edit_it(staff, contact):
    from django.contrib.auth import get_user_model
    from django.test import Client

    admin = get_user_model().objects.create_user(username="direcao", role="ADMIN")
    staff_session, admin_session = Client(), Client()
    staff_session.force_login(staff)
    admin_session.force_login(admin)

    contact.address = "Rua Exemplo, 10"
    contact.save(update_fields=["address"])

    assert (
        staff_session.get(f"/api/v1/contacts/{contact.id}").json()["address"] == "Rua Exemplo, 10"
    )
    denied = staff_session.patch(
        f"/api/v1/contacts/{contact.id}",
        {"version": 1, "address": "Rua Nova, 20"},
        content_type="application/json",
    )
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "permission_denied"

    allowed = admin_session.patch(
        f"/api/v1/contacts/{contact.id}",
        {"version": 1, "address": "Rua Nova, 20"},
        content_type="application/json",
    )
    assert allowed.status_code == 501


def test_only_admins_may_export_contacts_and_export_excludes_citizen_card(staff, contact):
    from django.contrib.auth import get_user_model
    from django.test import Client

    from apps.core.models import AuditEvent

    admin = get_user_model().objects.create_user(username="direcao", role="ADMIN")
    anonymous_client, staff_session, admin_session = Client(), Client(), Client()
    staff_session.force_login(staff)
    admin_session.force_login(admin)

    contact.citizen_card = "98765432 1 ZZ9"
    contact.save(update_fields=["citizen_card"])

    assert anonymous_client.post("/api/v1/contacts/export").status_code == 401
    denied = staff_session.post("/api/v1/contacts/export")
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "permission_denied"
    assert not AuditEvent.objects.filter(action=AuditEvent.Action.EXPORT).exists()

    response = admin_session.post("/api/v1/contacts/export")

    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 1
    row = body["contacts"][0]
    assert (row["id"], row["display_name"], row["phone"], row["stage"]) == (
        str(contact.id),
        "Ana Teste",
        "+351910000001",
        "NOVO_CONTACTO",
    )
    assert "citizen_card" not in row
    assert "98765432" not in response.content.decode()
    event = AuditEvent.objects.get(action=AuditEvent.Action.EXPORT)
    assert event.changes == {
        "resource": [None, "contacts"],
        "count": [None, 1],
        "includes_citizen_card": [None, False],
    }
    assert event.ip_address == "127.0.0.1"


def test_unknown_contact_is_404(staff_client):
    response = staff_client.get(f"/api/v1/contacts/{uuid.uuid4()}")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_only_admins_may_reveal_the_citizen_card(staff_client, contact):
    response = staff_client.post(f"/api/v1/contacts/{contact.id}/citizen-card")

    assert response.status_code == 403


def test_admins_reach_the_audited_reveal_which_is_501_until_built(admin_client, contact):
    response = admin_client.post(f"/api/v1/contacts/{contact.id}/citizen-card")

    assert response.status_code == 501


def test_invalid_phone_is_a_field_error(staff_client):
    response = staff_client.post(
        "/api/v1/contacts", {"display_name": "Rui", "phone": "12"}, content_type="application/json"
    )

    assert response.status_code == 400
    assert "phone" in response.json()["error"]["details"]


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("get", "/api/v1/contacts", None),
        ("patch", "/api/v1/contacts/{id}", {"version": 1, "display_name": "Rui"}),
        ("get", "/api/v1/duplicates", None),
    ],
)
def test_unbuilt_operations_answer_501(staff_client, contact, method, path, body):
    response = getattr(staff_client, method)(
        path.format(id=contact.id), body, content_type="application/json"
    )

    assert response.status_code == 501
    assert response.json()["error"]["code"] == "not_implemented"


def test_consents_list_is_built(staff_client, contact):
    assert staff_client.get(f"/api/v1/contacts/{contact.id}/consents").json() == []


def test_staff_create_a_contact_with_its_card(staff_client, staff):
    response = staff_client.post(
        "/api/v1/contacts",
        {"display_name": "Rui Teste", "phone": "912 345 678"},
        content_type="application/json",
    )

    assert response.status_code == 201
    body = response.json()
    assert (body["phone"], body["source"], body["version"]) == ("+351912345678", "MANUAL", 1)
    from apps.contacts.models import Contact

    created = Contact.objects.get(id=body["id"])
    assert created.journey_card.stage == "NOVO_CONTACTO"
    assert created.created_by == staff


def test_staff_record_consent_for_a_contact(staff_client, staff, contact):
    response = staff_client.post(
        f"/api/v1/contacts/{contact.id}/consents",
        {
            "purpose": "MARKETING",
            "decision": "WITHDRAWN",
            "policy_version": "1.0",
            "source": "STAFF",
        },
        content_type="application/json",
    )

    assert response.status_code == 201
    consent = contact.consents.get()
    assert (consent.decision, consent.recorded_by) == ("WITHDRAWN", staff)
    assert (
        staff_client.get(f"/api/v1/contacts/{contact.id}/consents").json()[0]["decision"]
        == "WITHDRAWN"
    )
