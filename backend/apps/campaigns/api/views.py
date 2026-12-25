from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from apps.campaigns import selectors, services
from apps.core.request import client_ip

from .serializers import (
    AdCampaignChangeSerializer,
    AdCampaignListSerializer,
    AdCampaignSerializer,
    AdMetricsSerializer,
    CampaignSerializer,
    CampaignSummaryQuerySerializer,
    CampaignSummarySerializer,
    LeadReceiptSerializer,
    LeadSerializer,
    NewAdCampaignSerializer,
)


class CampaignListView(APIView):
    @extend_schema(responses=CampaignSerializer(many=True))
    def get(self, request):
        return Response(CampaignSerializer(selectors.active_campaigns(), many=True).data)


class CampaignSummaryView(APIView):
    """Leads and conversions by source and campaign (RF-27)."""

    @extend_schema(
        parameters=[CampaignSummaryQuerySerializer], responses=CampaignSummarySerializer(many=True)
    )
    def get(self, request):
        query = CampaignSummaryQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        rows = selectors.campaign_summary(**query.validated_data)
        return Response(CampaignSummarySerializer(rows, many=True).data)


class AdCampaignListView(APIView):
    """The clinic's ad campaigns, as Meta has them now (RF-28)."""

    @extend_schema(responses=AdCampaignListSerializer)
    def get(self, request):
        account, campaigns = services.refresh_ad_campaigns()
        return Response(AdCampaignListSerializer({"account": account, "campaigns": campaigns}).data)

    @extend_schema(request=NewAdCampaignSerializer, responses={201: AdCampaignSerializer})
    def post(self, request):
        data = NewAdCampaignSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        values = data.validated_data
        campaign = services.create_ad_campaign(
            request_key=values["id"],
            name=values["name"],
            objective=values["objective"],
            daily_budget_cents=values["daily_budget_cents"],
            actor=request.user,
        )
        return Response(AdCampaignSerializer(campaign).data, status=status.HTTP_201_CREATED)


class AdMetricsView(APIView):
    """What the clinic's ad campaigns spent and did, as Meta counts it (RF-29)."""

    @extend_schema(parameters=[CampaignSummaryQuerySerializer], responses=AdMetricsSerializer)
    def get(self, request):
        query = CampaignSummaryQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        metrics = services.ad_metrics(**query.validated_data)
        return Response(AdMetricsSerializer(metrics).data)


class AdCampaignView(APIView):
    @extend_schema(request=AdCampaignChangeSerializer, responses=AdCampaignSerializer)
    def patch(self, request, campaign_id):
        data = AdCampaignChangeSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        changes = dict(data.validated_data)
        campaign = services.change_ad_campaign(
            campaign_id=campaign_id,
            expected_version=changes.pop("version"),
            changes=changes,
            actor=request.user,
        )
        return Response(AdCampaignSerializer(campaign).data)


class LeadThrottle(AnonRateThrottle):
    scope = "leads"


class LeadView(APIView):
    """Public: the landing page and the website forms post here (no session, no CSRF)."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [LeadThrottle]

    @extend_schema(
        request=LeadSerializer, responses={201: LeadReceiptSerializer, 200: LeadReceiptSerializer}
    )
    def post(self, request):
        data = LeadSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        values = data.validated_data
        result = services.submit_lead(
            source=values["source"],
            idempotency_key=values["idempotency_key"],
            name=values["name"],
            phone=values["phone"],
            email=values["email"],
            privacy_accepted=values["privacy_accepted"],
            marketing_opt_in=values["marketing_opt_in"],
            policy_version=values["policy_version"],
            source_form=values["source_form"],
            service_code=values["service"],
            utm={key: value for key, value in values.items() if key.startswith("utm_")},
            ip_address=client_ip(request),
            user_agent=request.headers.get("User-Agent", "")[:500] or None,
        )
        receipt = {"submission": result.submission.id, "status": "received"}
        return Response(
            receipt, status=status.HTTP_201_CREATED if result.created else status.HTTP_200_OK
        )
