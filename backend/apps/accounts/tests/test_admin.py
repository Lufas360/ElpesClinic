import pytest
from django.contrib.admin.sites import site
from django.contrib.auth import get_user_model


@pytest.mark.django_db
def test_staff_accounts_cannot_be_deleted_from_the_admin(rf):
    admin = site._registry[get_user_model()]

    assert admin.has_delete_permission(rf.get("/")) is False
