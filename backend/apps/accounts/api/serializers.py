from rest_framework import serializers

from apps.accounts.models import User


class MeSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "username", "display_name", "role"]
        read_only_fields = fields


class StaffMemberSerializer(serializers.ModelSerializer):
    display_name = serializers.CharField(source="__str__", read_only=True)

    class Meta:
        model = User
        fields = ["id", "display_name"]


class GoogleConnectionStatusSerializer(serializers.Serializer):
    state = serializers.ChoiceField(
        choices=["DEMO", "DISCONNECTED", "CONNECTED", "RECONNECT_REQUIRED"]
    )
    connected_at = serializers.DateTimeField(allow_null=True)


class GoogleOAuthCallbackQuerySerializer(serializers.Serializer):
    state = serializers.CharField(required=False, allow_blank=True, default="", max_length=512)
    code = serializers.CharField(required=False, allow_blank=True, default="", max_length=4096)
    error = serializers.CharField(required=False, allow_blank=True, default="", max_length=128)


class GoogleOAuthStartSerializer(serializers.Serializer):
    authorization_url = serializers.URLField()


class GoogleCalendarChoiceSerializer(serializers.Serializer):
    id = serializers.CharField()
    label = serializers.CharField()
    time_zone = serializers.CharField()
    selected = serializers.BooleanField()
    accessible = serializers.BooleanField()


class GoogleCalendarChoicesSerializer(serializers.Serializer):
    calendars = GoogleCalendarChoiceSerializer(many=True)


class GoogleCalendarSelectionSerializer(serializers.Serializer):
    calendar_ids = serializers.ListField(
        child=serializers.CharField(max_length=255), allow_empty=True
    )
