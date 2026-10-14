import pytest
from django.contrib.auth import get_user_model


@pytest.mark.django_db
def test_me_returns_the_signed_in_staff_member_and_sets_csrf_cookie(client):
    user = get_user_model().objects.create_user(username="rececao", display_name="Equipa Receção")
    client.force_login(user)

    response = client.get("/api/v1/me")

    assert response.status_code == 200
    assert response.json() == {
        "id": str(user.id),
        "username": "rececao",
        "display_name": "Equipa Receção",
        "role": "STAFF",
    }
    assert "csrftoken" in response.cookies


@pytest.mark.django_db
def test_me_requires_sign_in(client):
    assert client.get("/api/v1/me").status_code == 401


@pytest.mark.django_db
def test_inactive_user_is_refused(client):
    user = get_user_model().objects.create_user(username="antigo", is_active=False)
    client.force_login(user)

    assert client.get("/api/v1/me").status_code in {401, 403}
