import os
import subprocess
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[3]


def load_settings(**overrides):
    """Import the settings module in a clean process with the given environment."""
    env = {"PATH": os.environ["PATH"], "HOME": os.environ.get("HOME", "")}
    base = {"SECRET_KEY": "test-only", "DB_PASSWORD": "x", "APP_ENV": "development"}
    env.update({k: v for k, v in {**base, **overrides}.items() if v is not None})
    # Point dotenv at nothing so the developer's .env can't fill the gaps.
    code = "import dotenv; dotenv.load_dotenv = lambda *a, **k: None; import config.settings"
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

    assert "DEBUG must be off in production" in result.stderr


def test_unknown_app_env_is_rejected():
    assert "APP_ENV must be" in load_settings(APP_ENV="staging").stderr
