"""Reads for core platform tables such as the append-only audit trail (RF-22, RGPD §4.2)."""

from uuid import UUID

from django.db.models import QuerySet

from .models import AuditEvent


def audit_events(
    *,
    action: str | None = None,
    actor_id: UUID | None = None,
    entity_type: str | None = None,
) -> QuerySet[AuditEvent]:
    """Newest-first audit events for ADMIN security inspection."""
    rows = AuditEvent.objects.select_related("actor").all()
    if action is not None:
        rows = rows.filter(action=action)
    if actor_id is not None:
        rows = rows.filter(actor_id=actor_id)
    if entity_type is not None:
        rows = rows.filter(entity_type=entity_type)
    return rows.order_by("-occurred_at", "-id")
