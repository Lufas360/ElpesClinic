from django.db import models

from apps.core.crypto import REDACTED, is_sensitive
from apps.core.models import AuditEvent


def record_audit(
    *,
    actor,
    action: AuditEvent.Action,
    entity: models.Model,
    changes: dict | None = None,
    ip_address: str | None = None,
) -> AuditEvent:
    """Append an audit event. `changes` maps field names to [old, new]; sensitive ones are
    redacted."""
    sensitive = {f.name for f in entity._meta.get_fields() if is_sensitive(f)}
    safe_changes = {
        field: [REDACTED, REDACTED] if field in sensitive else values
        for field, values in (changes or {}).items()
    }
    return AuditEvent.objects.create(
        actor=actor,
        action=action,
        entity_type=entity._meta.label_lower,
        entity_id=entity.pk,
        changes=safe_changes,
        ip_address=ip_address,
    )
