from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.contacts import selectors
from apps.contacts.models import ConsentRecord, Contact, DuplicateCandidate, LeadSource
from apps.contacts.normalize import normalize_email, normalize_phone
from apps.core.api.serializers import VersionedSerializer
from apps.journey.api.serializers import CardSerializer
from apps.journey.models import ClinicService, JourneyStage
from apps.messaging.api.serializers import ConversationSerializer
from apps.scheduling.api.serializers import AppointmentSerializer


class PhoneField(serializers.CharField):
    """Accepts any common format and returns E.164 (+351…); rejects invalid numbers."""

    def to_internal_value(self, data):
        phone = normalize_phone(super().to_internal_value(data))
        if phone is None:
            raise serializers.ValidationError("Número de telefone inválido.")
        return phone


class EmailField(serializers.CharField):
    def to_internal_value(self, data):
        email = normalize_email(super().to_internal_value(data))
        try:
            validate_email(email)
        except DjangoValidationError:
            email = None
        if email is None:
            raise serializers.ValidationError("Email inválido.")
        return email


class ContactSummarySerializer(serializers.ModelSerializer):
    # Encrypted fields show as [REDACTED] unless declared, so exposure is always explicit.
    phone = serializers.CharField(read_only=True, allow_null=True)
    email = serializers.CharField(read_only=True, allow_null=True)
    stage = serializers.ChoiceField(
        source="journey_card.stage", choices=JourneyStage.choices, read_only=True
    )
    service_of_interest = serializers.CharField(
        source="journey_card.service_of_interest.label",
        default=None,
        allow_null=True,
        read_only=True,
    )
    last_activity_at = serializers.DateTimeField(source="last_activity", read_only=True)

    class Meta:
        model = Contact
        fields = [
            "id",
            "display_name",
            "phone",
            "email",
            "source",
            "stage",
            "service_of_interest",
            "last_activity_at",
            "version",
        ]


class ContactDetailSerializer(serializers.ModelSerializer):
    """Never includes the Cartão de Cidadão; ADMIN reveals it through its own audited call."""

    phone = serializers.CharField(read_only=True, allow_null=True)
    email = serializers.CharField(read_only=True, allow_null=True)
    address = serializers.CharField(read_only=True, allow_null=True)
    has_citizen_card = serializers.BooleanField(read_only=True)
    last_activity_at = serializers.DateTimeField(source="last_activity", read_only=True)
    campaign = serializers.CharField(
        source="campaign.label", default=None, allow_null=True, read_only=True
    )

    class Meta:
        model = Contact
        fields = [
            "id",
            "display_name",
            "phone",
            "email",
            "address",
            "has_citizen_card",
            "source",
            "campaign",
            "entered_at",
            "last_activity_at",
            "archived_at",
            "version",
        ]
        read_only_fields = fields


class ContactRecordSerializer(serializers.Serializer):
    """One contact as every page knows them: the same rows the board, the inbox and the agenda
    show, so opening it anywhere tells the same story."""

    contact = ContactDetailSerializer()
    card = CardSerializer()
    conversations = ConversationSerializer(many=True)
    appointments = AppointmentSerializer(many=True)


class ContactSearchSerializer(serializers.Serializer):
    q = serializers.CharField(
        required=False,
        default="",
        allow_blank=True,
        max_length=200,
        help_text="Name, phone or email",
    )
    source = serializers.ChoiceField(choices=LeadSource.choices, required=False)
    first = serializers.UUIDField(
        required=False, help_text="Someone just added: leads the list if it is among those found"
    )


class ContactCreateSerializer(serializers.Serializer):
    id = serializers.UUIDField(
        source="contact_id",
        required=False,
        help_text="Chosen by the page, so repeating a request whose answer was lost is safe",
    )
    display_name = serializers.CharField(max_length=200)
    phone = PhoneField(required=False)
    email = EmailField(required=False)
    source = serializers.ChoiceField(choices=LeadSource.choices, default=LeadSource.MANUAL)
    # One that was retired still confirms the request that asked for it; the service decides.
    service_of_interest = serializers.PrimaryKeyRelatedField(
        queryset=ClinicService.objects.all(), allow_null=True, required=False
    )


class ContactUpdateSerializer(VersionedSerializer):
    """`version` is required; every other field is optional and only sent when it changes."""

    display_name = serializers.CharField(max_length=200, required=False)
    phone = PhoneField(required=False, allow_null=True)
    email = EmailField(required=False, allow_null=True)
    address = serializers.CharField(required=False, allow_null=True, max_length=500)
    citizen_card = serializers.CharField(required=False, allow_null=True, max_length=30)


class CitizenCardSerializer(serializers.Serializer):
    citizen_card = serializers.CharField(allow_null=True)


class ConsentSerializer(serializers.ModelSerializer):
    class Meta:
        model = ConsentRecord
        fields = ["id", "purpose", "decision", "policy_version", "source", "recorded_at"]
        read_only_fields = ["id", "recorded_at"]


class DuplicateSerializer(serializers.ModelSerializer):
    contact_a = ContactSummarySerializer(read_only=True)
    contact_b = ContactSummarySerializer(read_only=True)
    reasons = serializers.SerializerMethodField(help_text="What the two share now")
    version = serializers.IntegerField(
        read_only=True, help_text="Grows with every change to either contact or its card"
    )

    class Meta:
        model = DuplicateCandidate
        fields = ["id", "contact_a", "contact_b", "reasons", "state", "detected_at", "version"]
        read_only_fields = fields

    @extend_schema_field(
        serializers.ListField(
            child=serializers.ChoiceField(choices=DuplicateCandidate.Reason.choices)
        )
    )
    def get_reasons(self, pair: DuplicateCandidate) -> list[str]:
        return selectors.shared_identifiers(first=pair.contact_a, second=pair.contact_b)

    def to_representation(self, pair: DuplicateCandidate) -> dict:
        for side in ("contact_a", "contact_b"):
            getattr(pair, side).last_activity = getattr(pair, f"{side}_last_activity")
        return super().to_representation(pair)


class DuplicateResolveSerializer(VersionedSerializer):
    decision = serializers.ChoiceField(
        choices=[DuplicateCandidate.State.NOT_DUPLICATE, DuplicateCandidate.State.MERGED]
    )
    keep = serializers.UUIDField(
        required=False, help_text="The contact that stays; required to merge"
    )
