"""Writes for staff-owned external account connections."""

from django.db import transaction
from django.utils import timezone

from apps.core.models import AuditEvent
from apps.core.services import record_audit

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
