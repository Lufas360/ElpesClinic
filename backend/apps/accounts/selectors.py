"""Reads for staff-owned external account connections."""

from django.conf import settings

from .models import GoogleCalendarConnection, User


def google_connection_status(*, user: User) -> dict:
    if settings.INTEGRATIONS == "fake":
        return {"state": "DEMO", "connected_at": None}
    row = GoogleCalendarConnection.objects.filter(user=user).first()
    return {
        "state": row.state if row else "DISCONNECTED",
        "connected_at": row.connected_at if row else None,
    }
