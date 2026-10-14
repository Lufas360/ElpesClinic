import os
import subprocess
import sys

import pytest
from django.contrib.auth import get_user_model
from django.test import override_settings

from apps.core.tests.test_settings import BACKEND, load_settings

DEV_MIDDLEWARE = "apps.core.dev.DevAutoLoginMiddleware"


@pytest.mark.django_db
def test_dev_auto_login_signs_in_the_configured_user(client, settings):
    get_user_model().objects.create_user(username="rececao")
    settings.DEV_AUTO_LOGIN_USER = "rececao"
    index = settings.MIDDLEWARE.index("django.contrib.auth.middleware.AuthenticationMiddleware")
    middleware = [*settings.MIDDLEWARE]
    middleware.insert(index + 1, DEV_MIDDLEWARE)

    with override_settings(MIDDLEWARE=middleware):
        response = client.get("/api/v1/me")

    assert response.status_code == 200
    assert response.json()["username"] == "rececao"


def test_dev_auto_login_is_refused_outside_development():
    result = load_settings(APP_ENV="test", DEV_AUTO_LOGIN_USER="rececao")

    assert "DEV_AUTO_LOGIN_USER is only allowed" in result.stderr


def test_dev_auto_login_is_off_unless_configured(settings):
    assert DEV_MIDDLEWARE not in settings.MIDDLEWARE or settings.DEV_AUTO_LOGIN_USER


def test_dev_auto_login_is_installed_in_development_when_configured():
    code = (
        "import dotenv; dotenv.load_dotenv = lambda *a, **k: None; import config.settings as s; "
        "print(s.MIDDLEWARE.index('apps.core.dev.DevAutoLoginMiddleware') "
        "- s.MIDDLEWARE.index('django.contrib.auth.middleware.AuthenticationMiddleware'))"
    )
    env = {
        "PATH": os.environ["PATH"],
        "APP_ENV": "development",
        "SECRET_KEY": "x",
        "DB_PASSWORD": "x",
        "DEV_AUTO_LOGIN_USER": "rececao",
        "DB_ENCRYPTION_KEY": "ZWVlZWVlZWVlZWVlZWVlZWVlZWVlZWVlZWVlZWVlZWU=",
        "DB_BLIND_INDEX_KEY": "aWlpaWlpaWlpaWlpaWlpaWlpaWlpaWlpaWlpaWlpaWk=",
    }
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=BACKEND, env=env, capture_output=True, text=True
    )

    assert result.stdout.strip() == "1", result.stderr  # right after authentication
