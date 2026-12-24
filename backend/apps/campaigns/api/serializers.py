from rest_framework import serializers

from apps.campaigns.models import Campaign, LeadSubmission
from apps.contacts.api.serializers import EmailField, PhoneField


class CampaignSerializer(serializers.ModelSerializer):
    class Meta:
        model = Campaign
        fields = ["id", "label", "source_system", "external_campaign_id", "utm_campaign"]


class CampaignSummaryQuerySerializer(serializers.Serializer):
    start = serializers.DateField()
    end = serializers.DateField()

    def validate(self, attrs):
        if attrs["end"] < attrs["start"]:
            raise serializers.ValidationError({"end": "O fim não pode ser antes do início."})
        return attrs


class CampaignSummarySerializer(serializers.Serializer):
    campaign = serializers.UUIDField(allow_null=True)
    label = serializers.CharField()
    source_system = serializers.ChoiceField(
        choices=Campaign.SourceSystem.choices, allow_null=True, help_text="Where the campaign runs"
    )
    external_campaign_id = serializers.CharField(allow_null=True)
    source = serializers.CharField(
        allow_null=True,
        help_text="Where these contacts came from: a LeadSource, or an older code that isn't one "
        "any more. Null for a campaign without contacts",
    )
    leads = serializers.IntegerField()
    booked = serializers.IntegerField()
    attended = serializers.IntegerField()


class LeadSerializer(serializers.Serializer):
    """The landing page and website form contract (RF-18, RF-19, RF-26)."""

    source = serializers.ChoiceField(
        choices=[LeadSubmission.Source.LANDING_PAGE, LeadSubmission.Source.WEBSITE_FORM]
    )
    idempotency_key = serializers.CharField(
        max_length=200, help_text="Generated once per form fill; resend it on retries."
    )
    name = serializers.CharField(max_length=200)
    phone = PhoneField(required=False, allow_null=True, default=None)
    email = EmailField(required=False, allow_null=True, default=None)
    service = serializers.SlugField(required=False, allow_null=True, default=None)
    privacy_accepted = serializers.BooleanField()
    marketing_opt_in = serializers.BooleanField(default=False)
    policy_version = serializers.CharField(max_length=20)
    source_form = serializers.CharField(
        max_length=100, required=False, default="", allow_blank=True
    )
    utm_source = serializers.CharField(max_length=150, required=False, allow_blank=True)
    utm_medium = serializers.CharField(max_length=150, required=False, allow_blank=True)
    utm_campaign = serializers.CharField(max_length=150, required=False, allow_blank=True)
    utm_content = serializers.CharField(max_length=150, required=False, allow_blank=True)
    utm_term = serializers.CharField(max_length=150, required=False, allow_blank=True)

    def validate(self, attrs):
        if not attrs["privacy_accepted"]:
            raise serializers.ValidationError(
                {"privacy_accepted": "É necessário aceitar os termos de privacidade."}
            )
        if not attrs.get("phone") and not attrs.get("email"):
            raise serializers.ValidationError(
                {"phone": "Indique um telefone ou um email para o podermos contactar."}
            )
        return attrs


class LeadReceiptSerializer(serializers.Serializer):
    """Deliberately minimal: a public caller learns nothing about existing contacts."""

    submission = serializers.UUIDField()
    status = serializers.CharField()
