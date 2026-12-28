"""Staff reads: who can own work, and each person's external account connection."""

from django.conf import settings
from django.db.models import QuerySet

from .models import GoogleCalendarConnection, User


def active_staff() -> QuerySet[User]:
    """Everyone who can be given a card or a task."""
    return User.objects.filter(is_active=True).order_by("display_name", "username")


def google_connection_status(*, user: User) -> dict:
    if settings.INTEGRATIONS == "fake":
        return {"state": "DEMO", "connected_at": None}
    row = GoogleCalendarConnection.objects.filter(user=user).first()
    return {
        "state": row.state if row else "DISCONNECTED",
        "connected_at": row.connected_at if row else None,
    }
