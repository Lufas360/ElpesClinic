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


class AdAccountSerializer(serializers.Serializer):
    account_id = serializers.CharField()
    name = serializers.CharField()
    currency = serializers.CharField(help_text="Every amount is in cents of this currency")
    active = serializers.BooleanField()
    min_daily_budget_cents = serializers.IntegerField()


class AdCampaignSerializer(serializers.Serializer):
    """A campaign as Meta has it. Its codes come from Meta, so there can be new ones."""

    external_campaign_id = serializers.CharField(source="campaign_id")
    name = serializers.CharField()
    objective = serializers.CharField()
    status = serializers.CharField(help_text="What people chose: ACTIVE or PAUSED")
    delivery = serializers.CharField(help_text="What Meta makes of it, like IN_PROCESS")
    daily_budget_cents = serializers.IntegerField(allow_null=True)
    lifetime_budget_cents = serializers.IntegerField(
        allow_null=True, help_text="Without either budget here, the ad sets have their own"
    )
    created_at = serializers.DateTimeField()
    version = serializers.CharField(help_text="Send it back with a change")


class AdCampaignListSerializer(serializers.Serializer):
    account = AdAccountSerializer()
    campaigns = AdCampaignSerializer(many=True)


class AdCampaignMetricsSerializer(serializers.Serializer):
    external_campaign_id = serializers.CharField(source="campaign_id")
    name = serializers.CharField()
    spend_cents = serializers.IntegerField()
    reach = serializers.IntegerField(help_text="People, so it can't be added up")
    clicks = serializers.IntegerField(help_text="On the ad's link")


class AdMetricsSerializer(serializers.Serializer):
    currency = serializers.CharField()
    campaigns = AdCampaignMetricsSerializer(many=True)


class NothingElseSerializer(serializers.Serializer):
    """Refuses what it doesn't know. Dropping it would look as if it had been done."""

    def validate(self, attrs):
        unknown = sorted(set(self.initial_data) - set(self.fields))
        if unknown:
            raise serializers.ValidationError(dict.fromkeys(unknown, "Não pode ser definido aqui."))
        return attrs


class NewAdCampaignSerializer(NothingElseSerializer):
    id = serializers.UUIDField(
        help_text="Chosen by the page. After a lost answer, the same request makes nothing twice."
    )
    name = serializers.CharField(max_length=200)
    objective = serializers.ChoiceField(
        choices=["OUTCOME_LEADS", "OUTCOME_TRAFFIC", "OUTCOME_ENGAGEMENT", "OUTCOME_AWARENESS"]
    )
    daily_budget_cents = serializers.IntegerField(min_value=1)


class AdCampaignChangeSerializer(NothingElseSerializer):
    version = serializers.CharField(max_length=100)
    name = serializers.CharField(max_length=200, required=False)
    status = serializers.ChoiceField(choices=["ACTIVE", "PAUSED"], required=False)
    daily_budget_cents = serializers.IntegerField(min_value=1, required=False)
    lifetime_budget_cents = serializers.IntegerField(min_value=1, required=False)

    def validate(self, attrs):
        if len(super().validate(attrs)) == 1:
            raise serializers.ValidationError("Indique o que quer alterar.")
        return attrs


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
