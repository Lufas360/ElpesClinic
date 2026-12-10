from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from apps.accounts.models import User


class MeSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "username", "display_name", "role"]
        read_only_fields = fields


class StaffUserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "display_name",
            "role",
            "is_active",
            "date_joined",
            "last_login",
        ]
        read_only_fields = fields


class StaffListQuerySerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=User.Role.choices, required=False)
    is_active = serializers.BooleanField(required=False, allow_null=True, default=None)


class StaffUserCreateSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150, validators=[User.username_validator])
    display_name = serializers.CharField(
        max_length=150, required=False, allow_blank=True, default=""
    )
    role = serializers.ChoiceField(choices=User.Role.choices, default=User.Role.STAFF)
    password = serializers.CharField(write_only=True, trim_whitespace=False, max_length=1024)

    def validate_username(self, value: str) -> str:
        normalized = User.normalize_username(value)
        if len(normalized) > 150:
            raise serializers.ValidationError(
                "Certifique-se de que este campo não tem mais de 150 caracteres."
            )
        try:
            User.username_validator(normalized)
        except DjangoValidationError as error:
            raise serializers.ValidationError(list(error.messages)) from error
        return normalized

    def validate(self, attrs):
        candidate = User(
            username=attrs["username"],
            display_name=attrs["display_name"],
            role=attrs["role"],
        )
        try:
            validate_password(attrs["password"], user=candidate)
        except DjangoValidationError as error:
            raise serializers.ValidationError({"password": list(error.messages)}) from error
        return attrs


class StaffUserUpdateSerializer(serializers.Serializer):
    display_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    role = serializers.ChoiceField(choices=User.Role.choices, required=False)
    is_active = serializers.BooleanField(required=False)

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError("Indique pelo menos um campo para alterar.")
        return attrs


class AdminRevokeSessionsSerializer(serializers.Serializer):
    revoked = serializers.BooleanField()
    user_id = serializers.UUIDField()


class CsrfSerializer(serializers.Serializer):
    csrf = serializers.BooleanField()


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, trim_whitespace=False, max_length=1024)


class LogoutSerializer(serializers.Serializer):
    signed_out = serializers.BooleanField()


class RevokeSessionsSerializer(serializers.Serializer):
    revoked = serializers.BooleanField()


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
