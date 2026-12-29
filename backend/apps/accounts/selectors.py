"""Reads for staff accounts and external account connections."""

from uuid import UUID

from django.conf import settings
from django.db.models import QuerySet
from django.shortcuts import get_object_or_404

from .models import GoogleCalendarConnection, User


def staff_users(*, role: str | None = None, is_active: bool | None = None) -> QuerySet[User]:
    """Individual staff accounts ordered stably for ADMIN management (RF-21)."""
    rows = User.objects.all()
    if role is not None:
        rows = rows.filter(role=role)
    if is_active is not None:
        rows = rows.filter(is_active=is_active)
    return rows.order_by("username", "id")


def get_staff_user(*, user_id: UUID) -> User:
    """One staff account or 404."""
    return get_object_or_404(User, id=user_id)


def google_connection_status(*, user: User) -> dict:
    if settings.INTEGRATIONS == "fake":
        return {"state": "DEMO", "connected_at": None}
    row = GoogleCalendarConnection.objects.filter(user=user).first()
    return {
        "state": row.state if row else "DISCONNECTED",
        "connected_at": row.connected_at if row else None,
    }
