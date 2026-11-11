"""Google web-server OAuth exchange. Credentials and tokens stay on the server."""

import base64
import hashlib
from urllib.parse import urlencode

from django.conf import settings

from .errors import ProviderRejected, ProviderUnavailable
from .google_calendar import _exchange

SCOPES = (
    "openid",
    "email",
    "https://www.googleapis.com/auth/calendar.events",
    "https://www.googleapis.com/auth/calendar.calendarlist.readonly",
)


def authorization_url(*, state: str, code_verifier: str) -> str:
    challenge = base64.urlsafe_b64encode(hashlib.sha256(code_verifier.encode()).digest()).rstrip(
        b"="
    )
    return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(
        {
            "client_id": settings.GOOGLE_CLIENT_ID,
            "redirect_uri": settings.GOOGLE_REDIRECT_URI,
            "response_type": "code",
            "scope": " ".join(SCOPES),
            "access_type": "offline",
            "prompt": "consent select_account",
            "state": state,
            "code_challenge": challenge.decode(),
            "code_challenge_method": "S256",
        }
    )


def exchange_code(*, code: str, code_verifier: str) -> dict:
    status, body = _exchange(
        "oauth2.googleapis.com",
        "POST",
        "/token",
        {"Content-Type": "application/x-www-form-urlencoded"},
        urlencode(
            {
                "client_id": settings.GOOGLE_CLIENT_ID,
                "client_secret": settings.GOOGLE_CLIENT_SECRET,
                "redirect_uri": settings.GOOGLE_REDIRECT_URI,
                "grant_type": "authorization_code",
                "code": code,
                "code_verifier": code_verifier,
            }
        ).encode(),
    )
    if status == 429 or status >= 500:
        raise ProviderUnavailable()
    if status != 200 or not isinstance(body, dict):
        raise ProviderRejected()
    return body


def fetch_identity(*, access_token: str) -> dict:
    status, body = _exchange(
        "openidconnect.googleapis.com",
        "GET",
        "/v1/userinfo",
        {"Authorization": f"Bearer {access_token}"},
        None,
    )
    if status == 429 or status >= 500:
        raise ProviderUnavailable()
    if status != 200 or not isinstance(body, dict):
        raise ProviderRejected()
    return body
