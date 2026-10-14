from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.campaigns import selectors

from .serializers import (
    CampaignSerializer,
    CampaignSummaryQuerySerializer,
    CampaignSummarySerializer,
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
