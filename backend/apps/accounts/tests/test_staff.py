"""The staff members a card, task or conversation can be assigned to."""

import pytest
from django.contrib.auth import get_user_model

pytestmark = pytest.mark.django_db


def test_the_staff_list_offers_only_active_people_and_never_a_blank_name(staff_client, staff):
    users = get_user_model().objects
    users.create_user(username="sem-nome")
    users.create_user(username="antiga", display_name="Antiga", is_active=False)

    rows = staff_client.get("/api/v1/staff").json()

    assert {row["display_name"] for row in rows} == {"Equipa Receção", "sem-nome"}
    assert {"id": str(staff.id), "display_name": "Equipa Receção"} in rows


def test_the_staff_list_requires_sign_in(client):
    assert client.get("/api/v1/staff").status_code == 401
