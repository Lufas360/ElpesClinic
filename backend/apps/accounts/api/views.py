from django.http import HttpResponseRedirect
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts import selectors, services

from .serializers import (
    GoogleCalendarChoicesSerializer,
    GoogleCalendarSelectionSerializer,
    GoogleConnectionStatusSerializer,
    GoogleOAuthStartSerializer,
    MeSerializer,
)


@method_decorator(ensure_csrf_cookie, name="dispatch")
class MeView(APIView):
    """The signed-in staff member. Also sets the CSRF cookie the web app sends back."""

    @extend_schema(responses=MeSerializer, operation_id="me_retrieve")
    def get(self, request):
        return Response(MeSerializer(request.user).data)


class GoogleConnectionStatusView(APIView):
    @extend_schema(responses=GoogleConnectionStatusSerializer)
    def get(self, request):
        return Response(
            GoogleConnectionStatusSerializer(
                selectors.google_connection_status(user=request.user)
            ).data
        )


class GoogleOAuthStartView(APIView):
    @extend_schema(request=None, responses=GoogleOAuthStartSerializer)
    def post(self, request):
        url = services.begin_google_oauth(user=request.user, session=request.session)
        return Response(GoogleOAuthStartSerializer({"authorization_url": url}).data)


class GoogleOAuthCallbackView(APIView):
    @extend_schema(
        parameters=[
            OpenApiParameter("state", str, required=False),
            OpenApiParameter("code", str, required=False),
            OpenApiParameter("error", str, required=False),
        ],
        responses={302: None},
    )
    def get(self, request):
        from .serializers import GoogleOAuthCallbackQuerySerializer

        query = GoogleOAuthCallbackQuerySerializer(data=request.query_params)
        if query.is_valid():
            result = services.complete_google_oauth(
                user=request.user, session=request.session, **query.validated_data
            )
        else:
            request.session.pop("google_calendar_oauth", None)
            result = "invalid_state"
        location = "/#agenda" if result == "connected" else f"/?google_calendar={result}#agenda"
        return HttpResponseRedirect(location)


class GoogleCalendarChoicesView(APIView):
    @extend_schema(responses=GoogleCalendarChoicesSerializer)
    def get(self, request):
        return Response({"calendars": services.available_google_calendars(user=request.user)})


class GoogleCalendarSelectionView(APIView):
    @extend_schema(
        request=GoogleCalendarSelectionSerializer, responses=GoogleCalendarChoicesSerializer
    )
    def put(self, request):
        serializer = GoogleCalendarSelectionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(
            {
                "calendars": services.select_google_calendars(
                    user=request.user, calendar_ids=serializer.validated_data["calendar_ids"]
                )
            }
        )
