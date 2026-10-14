from rest_framework import serializers

from apps.campaigns.models import Campaign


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
    source = serializers.CharField()
    leads = serializers.IntegerField()
    booked = serializers.IntegerField()
    attended = serializers.IntegerField()
