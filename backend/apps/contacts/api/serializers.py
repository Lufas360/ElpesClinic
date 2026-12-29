from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from rest_framework import serializers

from apps.contacts.models import ConsentRecord, Contact, DuplicateCandidate, LeadSource
from apps.contacts.normalize import normalize_email, normalize_phone
from apps.core.api.serializers import VersionedSerializer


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
    phone = serializers.CharField(read_only=True)
    email = serializers.CharField(read_only=True)
    stage = serializers.CharField(source="journey_card.stage", read_only=True)

    class Meta:
        model = Contact
        fields = ["id", "display_name", "phone", "email", "source", "stage", "last_activity_at"]


class ContactDetailSerializer(serializers.ModelSerializer):
    """Never includes the Cartão de Cidadão; ADMIN reveals it through its own audited call."""

    phone = serializers.CharField(read_only=True)
    email = serializers.CharField(read_only=True)
    address = serializers.CharField(read_only=True)
    has_citizen_card = serializers.SerializerMethodField()
    campaign = serializers.CharField(source="campaign.label", default=None, read_only=True)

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

    def get_has_citizen_card(self, contact) -> bool:
        return contact.citizen_card is not None


class ContactSearchSerializer(serializers.Serializer):
    q = serializers.CharField(
        required=False,
        default="",
        allow_blank=True,
        max_length=200,
        help_text="Name, phone or email",
    )


class ContactCreateSerializer(serializers.Serializer):
    display_name = serializers.CharField(max_length=200)
    phone = PhoneField(required=False)
    email = EmailField(required=False)
    source = serializers.ChoiceField(choices=LeadSource.choices, default=LeadSource.MANUAL)


class ContactUpdateSerializer(VersionedSerializer):
    """`version` is required; every other field is optional and only sent when it changes."""

    display_name = serializers.CharField(max_length=200, required=False)
    phone = PhoneField(required=False, allow_null=True)
    email = EmailField(required=False, allow_null=True)
    address = serializers.CharField(required=False, allow_null=True)
    citizen_card = serializers.CharField(required=False, allow_null=True, max_length=30)


class CitizenCardSerializer(serializers.Serializer):
    citizen_card = serializers.CharField(allow_null=True)


class ContactExportItemSerializer(serializers.ModelSerializer):
    """Bulk export row: explicitly excludes Cartão de Cidadão by default (RNF-09)."""

    phone = serializers.CharField(allow_null=True, read_only=True)
    email = serializers.CharField(allow_null=True, read_only=True)
    address = serializers.CharField(allow_null=True, read_only=True)
    stage = serializers.CharField(
        source="journey_card.stage", default=None, allow_null=True, read_only=True
    )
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
            "source",
            "campaign",
            "stage",
            "entered_at",
            "last_activity_at",
            "archived_at",
            "anonymized_at",
        ]
        read_only_fields = fields


class ContactExportSerializer(serializers.Serializer):
    exported_at = serializers.DateTimeField()
    count = serializers.IntegerField()
    contacts = ContactExportItemSerializer(many=True)


class ConsentSerializer(serializers.ModelSerializer):
    class Meta:
        model = ConsentRecord
        fields = ["id", "purpose", "decision", "policy_version", "source", "recorded_at"]
        read_only_fields = ["id", "recorded_at"]


class DuplicateSerializer(serializers.ModelSerializer):
    contact_a = ContactSummarySerializer(read_only=True)
    contact_b = ContactSummarySerializer(read_only=True)

    class Meta:
        model = DuplicateCandidate
        fields = ["id", "contact_a", "contact_b", "reasons", "state", "detected_at"]


class DuplicateResolveSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(
        choices=[DuplicateCandidate.State.NOT_DUPLICATE, DuplicateCandidate.State.MERGED]
    )
