import pytest
from django.contrib.auth import get_user_model


@pytest.mark.django_db
def test_staff_user_defaults_to_staff_role_with_uuid_id():
    user = get_user_model().objects.create_user(username="rececao", password="x-long-password")

    assert user.role == "STAFF"
    assert not user.is_clinic_admin
    assert len(str(user.pk)) == 36


@pytest.mark.django_db
def test_admin_role_is_clinic_admin():
    user = get_user_model().objects.create_user(username="direcao", role="ADMIN")

    assert user.is_clinic_admin
    assert str(user) == "direcao"
