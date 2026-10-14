import pytest
from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command


@pytest.mark.django_db
def test_seed_dev_is_idempotent():
    call_command("seed_dev")
    call_command("seed_dev")

    users = get_user_model().objects.order_by("username")
    assert [(u.username, u.role) for u in users] == [("direcao", "ADMIN"), ("rececao", "STAFF")]
    assert not users[0].has_usable_password()


@pytest.mark.django_db
def test_seed_dev_refuses_production(settings):
    settings.APP_ENV = "production"

    with pytest.raises(CommandError):
        call_command("seed_dev")

    assert not get_user_model().objects.exists()
