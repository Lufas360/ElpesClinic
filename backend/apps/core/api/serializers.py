from rest_framework import serializers


class VersionedSerializer(serializers.Serializer):
    """Writes to versioned rows send the version they read; a stale one gets 409."""

    version = serializers.IntegerField(min_value=1)
