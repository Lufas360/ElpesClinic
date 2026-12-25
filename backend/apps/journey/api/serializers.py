from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import NotFound

from apps.accounts.models import User
from apps.contacts.models import Contact, LeadSource
from apps.core.api.serializers import VersionedSerializer
from apps.journey.models import (
    ClinicService,
    FollowUp,
    JourneyCard,
    JourneyStage,
    Note,
    StageHistory,
)


class ClinicServiceSerializer(serializers.ModelSerializer):
    class Meta:
        model = ClinicService
        fields = ["id", "code", "label"]


class CardSerializer(serializers.ModelSerializer):
    contact_name = serializers.CharField(source="contact.display_name", read_only=True)
    contact_source = serializers.ChoiceField(
        source="contact.source", choices=LeadSource.choices, read_only=True
    )
    last_activity_at = serializers.DateTimeField(source="last_activity", read_only=True)
    conversation = serializers.UUIDField(
        allow_null=True, read_only=True, help_text="Of this contact, where something was said last"
    )
    service_of_interest = ClinicServiceSerializer(read_only=True, allow_null=True)
    owner_name = serializers.CharField(source="owner", allow_null=True, read_only=True)

    class Meta:
        model = JourneyCard
        fields = [
            "id",
            "contact",
            "contact_name",
            "contact_source",
            "last_activity_at",
            "conversation",
            "stage",
            "stage_entered_at",
            "service_of_interest",
            "owner",
            "owner_name",
            "withdrawal_reason",
            "version",
        ]
        read_only_fields = fields


class MoveCardSerializer(VersionedSerializer):
    to_stage = serializers.ChoiceField(choices=JourneyStage.choices)
    reason = serializers.CharField(required=False, allow_blank=True, default="", max_length=500)

    def validate(self, attrs):
        if attrs["to_stage"] == JourneyStage.DESISTIU and not attrs["reason"].strip():
            raise serializers.ValidationError({"reason": "Indique o motivo da desistência."})
        return attrs


class CardUpdateSerializer(VersionedSerializer):
    """Exactly one change per request, so each maps to one compare-and-swap service call."""

    service_of_interest = serializers.PrimaryKeyRelatedField(
        queryset=ClinicService.objects.filter(is_active=True), allow_null=True, required=False
    )
    owner = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(is_active=True), allow_null=True, required=False
    )

    def validate(self, attrs):
        changes = {"service_of_interest", "owner"} & attrs.keys()
        if len(changes) != 1:
            raise serializers.ValidationError(
                "Altere um campo de cada vez: serviço ou responsável."
            )
        return attrs


class BoardQuerySerializer(serializers.Serializer):
    owner = serializers.UUIDField(required=False)
    service = serializers.UUIDField(required=False)


class FollowUpQuerySerializer(serializers.Serializer):
    owner = serializers.UUIDField(required=False)
    contact = serializers.UUIDField(required=False)


class StageHistorySerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor", allow_null=True, read_only=True)

    class Meta:
        model = StageHistory
        fields = [
            "id",
            "from_stage",
            "to_stage",
            "source",
            "actor",
            "actor_name",
            "reason",
            "occurred_at",
        ]
        read_only_fields = fields


REPEATABLE = "Chosen by the page, so repeating a request whose answer was lost is safe"


class NoteCreateSerializer(serializers.Serializer):
    id = serializers.UUIDField(source="note_id", required=False, help_text=REPEATABLE)
    body = serializers.CharField(max_length=5000)


class NoteSerializer(serializers.ModelSerializer):
    body = serializers.CharField(read_only=True)  # encrypted: declared to be shown (crypto.py)
    author_name = serializers.CharField(source="author", read_only=True)

    class Meta:
        model = Note
        fields = ["id", "body", "author", "author_name", "created_at"]
        read_only_fields = fields


class FollowUpDueField(serializers.DateTimeField):
    def enforce_timezone(self, value):
        if timezone.is_naive(value):
            raise serializers.ValidationError("Indique a data com fuso horário.")
        return super().enforce_timezone(value)


class FollowUpContactField(serializers.PrimaryKeyRelatedField):
    def to_internal_value(self, data):
        try:
            return super().to_internal_value(data)
        except serializers.ValidationError as error:
            if error.get_codes() == ["does_not_exist"]:
                raise NotFound() from error
            raise


class FollowUpSerializer(serializers.ModelSerializer):
    contact = FollowUpContactField(queryset=Contact.objects.only("id"))
    contact_name = serializers.CharField(source="contact.display_name", read_only=True)
    due_at = FollowUpDueField()
    owner_name = serializers.CharField(source="owner", read_only=True)

    class Meta:
        model = FollowUp
        fields = [
            "id",
            "contact",
            "contact_name",
            "title",
            "due_at",
            "owner",
            "owner_name",
            "waiting_on",
            "state",
            "completed_at",
            "version",
        ]
        read_only_fields = ["id", "state", "completed_at", "version"]


class FollowUpCreateSerializer(FollowUpSerializer):
    id = serializers.UUIDField(source="follow_up_id", required=False, help_text=REPEATABLE)

    class Meta:
        model = FollowUp
        fields = ["id", "contact", "title", "due_at", "owner", "waiting_on"]
