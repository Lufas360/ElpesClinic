import base64
import os
import subprocess
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[3]


def load_settings(then="", **overrides):
    """Import the settings module in a clean process with the given environment, and `then` run
    some code."""
    env = {"PATH": os.environ["PATH"], "HOME": os.environ.get("HOME", "")}
    base = {
        "SECRET_KEY": "test-only",
        "DB_PASSWORD": "x",
        "APP_ENV": "development",
        "DB_ENCRYPTION_KEY": base64.b64encode(b"e" * 32).decode(),
        "DB_BLIND_INDEX_KEY": base64.b64encode(b"i" * 32).decode(),
    }
    env.update({k: v for k, v in {**base, **overrides}.items() if v is not None})
    # Point dotenv at nothing so the developer's .env can't fill the gaps.
    code = "import dotenv; dotenv.load_dotenv = lambda *a, **k: None; import config.settings\n"
    code += then
    return subprocess.run(
        [sys.executable, "-c", code], cwd=BACKEND, env=env, capture_output=True, text=True
    )


def test_settings_load_with_required_variables():
    assert load_settings().returncode == 0


def test_missing_secret_key_names_the_variable():
    result = load_settings(SECRET_KEY=None)

    assert result.returncode != 0
    assert "Set the SECRET_KEY environment variable" in result.stderr


@pytest.mark.parametrize("value", [None, ""])
def test_missing_db_password_names_the_variable(value):
    result = load_settings(DB_PASSWORD=value)

    assert result.returncode != 0
    assert "Set the DB_PASSWORD environment variable" in result.stderr


def test_production_refuses_debug():
    result = load_settings(APP_ENV="production", DEBUG="true", CSRF_TRUSTED_ORIGINS="https://x")

    assert result.returncode != 0
    assert "DEBUG must be off in production" in result.stderr


def test_unknown_app_env_is_rejected():
    result = load_settings(APP_ENV="staging")

    assert result.returncode != 0
    assert "APP_ENV must be" in result.stderr


KEY = base64.b64encode(b"a" * 32).decode()


def test_encryption_keys_must_be_32_bytes_of_base64():
    short = base64.b64encode(b"short").decode()

    assert "must decode to exactly 32 bytes" in load_settings(DB_ENCRYPTION_KEY=short).stderr
    assert "must be base64" in load_settings(DB_ENCRYPTION_KEY="not base64!").stderr
    assert "must be base64" in load_settings(DB_BLIND_INDEX_KEY="chave-ção").stderr


def test_encryption_and_index_keys_must_differ():
    result = load_settings(DB_ENCRYPTION_KEY=KEY, DB_BLIND_INDEX_KEY=KEY)

    assert "must differ" in result.stderr


def test_production_refuses_fake_integrations():
    result = load_settings(
        APP_ENV="production", DEBUG="false", CSRF_TRUSTED_ORIGINS="https://x", INTEGRATIONS="fake"
    )

    assert "Production must use INTEGRATIONS=live" in result.stderr


def test_without_its_version_the_ads_connection_is_not_set_up_and_sends_nothing():
    result = load_settings(
        then="""
import django
django.setup()
from apps.integrations import meta_ads, providers
def sent(*args, **kwargs): raise SystemExit("sent")
meta_ads._exchange = sent
providers.ads().list_campaigns()
""",
        DJANGO_SETTINGS_MODULE="config.settings",
        INTEGRATIONS="live",
        MARKETING_API_TOKEN="fictional-token",
        META_AD_ACCOUNT_ID="9001",
    )

    assert result.stderr.strip().endswith("MetaNotConfigured")


def test_integrations_must_be_fake_or_live():
    result = load_settings(INTEGRATIONS="mock")

    assert result.returncode != 0
    assert "INTEGRATIONS must be fake or live" in result.stderr
