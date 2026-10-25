"""Writes for staff-owned external account connections."""

import secrets

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.core.errors import DomainError
from apps.core.models import AuditEvent
from apps.core.services import record_audit
from apps.integrations import google_oauth
from apps.integrations.errors import ProviderError, ProviderUnavailable

from .models import GoogleCalendarConnection, User


@transaction.atomic
def save_google_connection(
    *, actor: User, google_subject: str, account_email: str, refresh_token: str, scopes: str
) -> GoogleCalendarConnection:
    """Persist a server-obtained grant. Never expose this service as a token-taking API."""
    if not all((google_subject, account_email, refresh_token, scopes)):
        raise ValueError("A complete Google grant is required.")
    row, created = GoogleCalendarConnection.objects.update_or_create(
        user=actor,
        defaults={
            "google_subject": google_subject,
            "account_email": account_email,
            "refresh_token": refresh_token,
            "scopes": scopes,
            "state": GoogleCalendarConnection.State.CONNECTED,
            "connected_at": timezone.now(),
            "last_verified_at": None,
        },
    )
    record_audit(
        actor=actor,
        action=AuditEvent.Action.LINK if created else AuditEvent.Action.UPDATE,
        entity=row,
    )
    return row


def begin_google_oauth(*, user: User, session) -> str:
    if settings.INTEGRATIONS != "live" or not all(
        (settings.GOOGLE_CLIENT_ID, settings.GOOGLE_CLIENT_SECRET, settings.GOOGLE_REDIRECT_URI)
    ):
        raise DomainError(
            {
                "code": "calendar_oauth_not_configured",
                "message": "A ligação Google não está configurada.",
            }
        )
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    session["google_calendar_oauth"] = {
        "state": state,
        "verifier": verifier,
        "user_id": str(user.id),
        "started_at": timezone.now().timestamp(),
    }
    return google_oauth.authorization_url(state=state, code_verifier=verifier)


def complete_google_oauth(*, user: User, session, state: str, code: str, error: str) -> str:
    """Consume one session-bound callback and return a safe, fixed UI result code."""
    pending = session.pop("google_calendar_oauth", None)
    if not isinstance(pending, dict):
        return "invalid_state"
    elapsed = timezone.now().timestamp() - pending.get("started_at", 0)
    if (
        not isinstance(state, str)
        or not secrets.compare_digest(state, pending.get("state", ""))
        or pending.get("user_id") != str(user.id)
        or not 0 <= elapsed <= 600
    ):
        return "invalid_state"
    if error:
        return "denied" if error == "access_denied" else "authorization_required"
    if not code:
        return "authorization_required"
    try:
        token = google_oauth.exchange_code(code=code, code_verifier=pending["verifier"])
        scope = token.get("scope", "")
        granted = set(scope.split()) if isinstance(scope, str) else set()
        required = set(google_oauth.SCOPES) - {"email"}
        email_scopes = {"email", "https://www.googleapis.com/auth/userinfo.email"}
        if not required.issubset(granted) or not granted.intersection(email_scopes):
            return "permissions_missing"
        if not token.get("access_token"):
            return "authorization_required"
        if not token.get("refresh_token"):
            return "offline_access_missing"
        identity = google_oauth.fetch_identity(access_token=token["access_token"])
    except ProviderUnavailable:
        return "temporarily_unavailable"
    except (ProviderError, KeyError, TypeError, ValueError):
        return "authorization_required"
    if (
        not identity.get("sub")
        or not identity.get("email")
        or identity.get("email_verified") is not True
    ):
        return "authorization_required"
    save_google_connection(
        actor=user,
        google_subject=identity["sub"],
        account_email=identity["email"],
        refresh_token=token["refresh_token"],
        scopes=token["scope"],
    )
    return "connected"
