from rest_framework import serializers

from apps.accounts.models import User


class MeSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "username", "display_name", "role"]
        read_only_fields = fields


class GoogleConnectionStatusSerializer(serializers.Serializer):
    state = serializers.ChoiceField(
        choices=["DEMO", "DISCONNECTED", "CONNECTED", "RECONNECT_REQUIRED"]
    )
    connected_at = serializers.DateTimeField(allow_null=True)
