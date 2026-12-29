from rest_framework import serializers

from apps.core.models import AuditEvent


class VersionedSerializer(serializers.Serializer):
    """Writes to versioned rows send the version they read; a stale one gets 409."""

    version = serializers.IntegerField(min_value=1)


class AuditEventQuerySerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=AuditEvent.Action.choices, required=False)
    actor = serializers.UUIDField(required=False)
    entity_type = serializers.CharField(required=False, max_length=50)


class AuditEventSerializer(serializers.ModelSerializer):
    actor = serializers.UUIDField(source="actor_id", allow_null=True, read_only=True)
    actor_username = serializers.CharField(
        source="actor.username", default=None, allow_null=True, read_only=True
    )

    class Meta:
        model = AuditEvent
        fields = [
            "id",
            "actor",
            "actor_username",
            "action",
            "entity_type",
            "entity_id",
            "changes",
            "ip_address",
            "occurred_at",
        ]
        read_only_fields = fields
