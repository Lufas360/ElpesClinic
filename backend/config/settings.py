"""Django settings. Every value comes from the environment (R-SECRETS); see .env.example."""

import base64
import json
import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR.parent / ".env")


def env(name: str, default: str | None = None) -> str:
    value = os.environ.get(name, default)
    if value is None or value == "":
        raise ImproperlyConfigured(f"Set the {name} environment variable (see .env.example).")
    return value


def env_bool(name: str, default: bool) -> bool:
    return env(name, str(default)).lower() in {"1", "true", "yes"}


APP_ENV = env("APP_ENV", "development")
if APP_ENV not in {"development", "test", "production"}:
    raise ImproperlyConfigured("APP_ENV must be development, test or production.")

SECRET_KEY = env("SECRET_KEY")


def env_key(name: str) -> bytes:
    """A 32-byte key given as base64 (rgpd-tecnico.md §1.2)."""
    try:
        key = base64.b64decode(env(name), validate=True)
    except ValueError as error:  # binascii.Error, or non-ASCII input
        raise ImproperlyConfigured(f"{name} must be base64.") from error
    if len(key) != 32:
        raise ImproperlyConfigured(f"{name} must decode to exactly 32 bytes.")
    return key


FIELD_ENCRYPTION_KEY = env_key("DB_ENCRYPTION_KEY")
BLIND_INDEX_KEY = env_key("DB_BLIND_INDEX_KEY")
if FIELD_ENCRYPTION_KEY == BLIND_INDEX_KEY:
    raise ImproperlyConfigured("DB_ENCRYPTION_KEY and DB_BLIND_INDEX_KEY must differ.")
DEBUG = env_bool("DEBUG", APP_ENV == "development")
ALLOWED_HOSTS = env("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
    "rest_framework",
    "drf_spectacular",
    "django_tasks",
    "django_tasks_db",
    "apps.core",
    "apps.accounts",
    "apps.contacts",
    "apps.journey",
    "apps.scheduling",
    "apps.messaging",
    "apps.campaigns",
    "apps.integrations",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

# Development only (until TEE-7 sign-in): sign every request in as this seeded user.
DEV_AUTO_LOGIN_USER = os.environ.get("DEV_AUTO_LOGIN_USER", "")
if DEV_AUTO_LOGIN_USER:
    if APP_ENV != "development":
        raise ImproperlyConfigured("DEV_AUTO_LOGIN_USER is only allowed when APP_ENV=development.")
    auth_index = MIDDLEWARE.index("django.contrib.auth.middleware.AuthenticationMiddleware")
    MIDDLEWARE.insert(auth_index + 1, "apps.core.dev.DevAutoLoginMiddleware")

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("DB_NAME", "elpes"),
        "USER": env("DB_USER", "elpes"),
        "PASSWORD": env("DB_PASSWORD"),
        "HOST": env("DB_HOST", "localhost"),
        "PORT": env("DB_PORT", "5432"),
        "CONN_MAX_AGE": 60,
        "CONN_HEALTH_CHECKS": True,
    }
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# HTTP API (ADR 0001, R-ARCH-API): JSON only, signed-in staff by default, one error format.
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["apps.core.authentication.StaffSessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["apps.core.permissions.IsStaff"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_PAGINATION_CLASS": "apps.core.pagination.Pagination",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "apps.core.errors.exception_handler",
    "DEFAULT_THROTTLE_RATES": {"leads": env("LEAD_RATE_LIMIT", "20/hour")},
    # Trusted reverse proxies in front of Django. 0 = use REMOTE_ADDR and ignore X-Forwarded-For,
    # which clients can forge (apps/core/request.py).
    "NUM_PROXIES": int(env("NUM_PROXIES", "0")),
}
SPECTACULAR_SETTINGS = {
    "TITLE": "Elpes Clinic API",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "SERVE_PERMISSIONS": ["apps.core.permissions.IsStaff"],
    "COMPONENT_SPLIT_REQUEST": True,
    # Stable TypeScript names for choice sets that share a field name across models.
    "ENUM_NAME_OVERRIDES": {
        "JourneyStageEnum": "apps.journey.models.JourneyStage",
        "LeadSourceEnum": "apps.contacts.models.LeadSource",
        "ConsentSourceEnum": "apps.contacts.models.ConsentRecord.Source",
        "StageChangeSourceEnum": "apps.journey.models.StageHistory.Source",
        "AppointmentStateEnum": "apps.scheduling.models.AppointmentState",
        "ProviderEnum": "apps.messaging.models.Provider",
        "ConversationStateEnum": "apps.messaging.models.Conversation.State",
        "MessageStateEnum": "apps.messaging.models.Message.State",
        "FollowUpStateEnum": "apps.journey.models.FollowUp.State",
        "FollowUpWaitingOnEnum": "apps.journey.models.FollowUp.WaitingOn",
        "AppointmentReplyEnum": "apps.messaging.models.Message.AppointmentReply",
    },
}

# Provider clients (apps/integrations/providers.py): in-memory fakes or the real APIs.
INTEGRATIONS = env("INTEGRATIONS", "live" if APP_ENV == "production" else "fake")
GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "")
GOOGLE_REFRESH_TOKEN = os.environ.get("GOOGLE_REFRESH_TOKEN", "")
GOOGLE_REDIRECT_URI = os.environ.get("GOOGLE_REDIRECT_URI", "")
if INTEGRATIONS not in {"fake", "live"}:
    raise ImproperlyConfigured("INTEGRATIONS must be fake or live.")
if APP_ENV == "production" and INTEGRATIONS != "live":
    raise ImproperlyConfigured("Production must use INTEGRATIONS=live; fakes would claim success.")
META_APP_SECRET = os.environ.get("META_APP_SECRET", "")
META_VERIFY_TOKEN = os.environ.get("META_VERIFY_TOKEN", "")
META_ACCESS_TOKEN = os.environ.get("META_ACCESS_TOKEN") or os.environ.get(
    "WHATSAPP_ACCESS_TOKEN", ""
)
META_PAGE_ID = os.environ.get("META_PAGE_ID", "")
META_PAGE_ACCESS_TOKEN = os.environ.get("META_PAGE_ACCESS_TOKEN", "")
META_GRAPH_VERSION = os.environ.get("META_GRAPH_VERSION", "v22.0")
MARKETING_API_TOKEN = os.environ.get("MARKETING_API_TOKEN", "")
META_AD_ACCOUNT_ID = os.environ.get("META_AD_ACCOUNT_ID", "")
MARKETING_API_VERSION = os.environ.get("MARKETING_API_VERSION", "")


def unique_template_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate template configuration key.")
        result[key] = value
    return result


def reject_template_noninteger_number(_value):
    raise ValueError("Invalid template configuration value.")


try:
    MESSAGING_LIVE_WHATSAPP_TEMPLATES = json.loads(
        os.environ.get("MESSAGING_LIVE_WHATSAPP_TEMPLATES", "{}"),
        object_pairs_hook=unique_template_keys,
        parse_constant=reject_template_noninteger_number,
        parse_float=reject_template_noninteger_number,
    )
except (ValueError, RecursionError) as error:
    raise ImproperlyConfigured(
        "MESSAGING_LIVE_WHATSAPP_TEMPLATES must be a JSON object."
    ) from error
if not isinstance(MESSAGING_LIVE_WHATSAPP_TEMPLATES, dict):
    raise ImproperlyConfigured("MESSAGING_LIVE_WHATSAPP_TEMPLATES must be a JSON object.")

# Background jobs: a Postgres-backed queue run by `manage.py db_worker` (ADR 0001).
TASKS = {"default": {"BACKEND": "django_tasks_db.DatabaseBackend"}}

AUTH_USER_MODEL = "accounts.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "pt-pt"
TIME_ZONE = "Europe/Lisbon"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# Production hardening (rgpd-tecnico.md §1.1). TLS terminates at the reverse proxy.
if APP_ENV == "production":
    if DEBUG:
        raise ImproperlyConfigured("DEBUG must be off in production.")
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = True
    SECURE_HSTS_SECONDS = 63072000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    CSRF_TRUSTED_ORIGINS = env("CSRF_TRUSTED_ORIGINS").split(",")

# Logs carry identifiers only, never personal data (R-PII, rgpd-tecnico.md §4.1).
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "{asctime} {levelname} {name} {message}", "style": "{"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", "INFO")},
    "loggers": {"django.request": {"level": "ERROR"}},
}
