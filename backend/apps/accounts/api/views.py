from django.http import HttpResponseRedirect
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from apps.accounts import selectors, services
from apps.core.api.views import PAGE_PARAMETERS, ListAPIView, paginated
from apps.core.authentication import enforce_csrf
from apps.core.errors import DomainError
from apps.core.permissions import IsClinicAdmin
from apps.core.request import client_ip

from .serializers import (
    AdminRevokeSessionsSerializer,
    CsrfSerializer,
    GoogleCalendarChoicesSerializer,
    GoogleCalendarSelectionSerializer,
    GoogleConnectionStatusSerializer,
    GoogleOAuthStartSerializer,
    LoginSerializer,
    LogoutSerializer,
    MeSerializer,
    RevokeSessionsSerializer,
    StaffListQuerySerializer,
    StaffUserCreateSerializer,
    StaffUserSerializer,
    StaffUserUpdateSerializer,
)


class CsrfThrottle(AnonRateThrottle):
    scope = "auth_csrf"


class LoginThrottle(AnonRateThrottle):
    scope = "login"


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CsrfView(APIView):
    """Public: issues the CSRF cookie needed before calling POST /api/v1/auth/login."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [CsrfThrottle]

    @extend_schema(responses=CsrfSerializer, operation_id="auth_csrf_retrieve")
    def get(self, request):
        return Response({"csrf": True})


class LoginView(APIView):
    """Public: signs an active staff account into a Django session with CSRF and rate limiting."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [LoginThrottle]

    @extend_schema(
        request=LoginSerializer, responses={200: MeSerializer}, operation_id="auth_login"
    )
    def post(self, request):
        enforce_csrf(request)
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = services.sign_in_staff(request=request._request, **serializer.validated_data)
        return Response(MeSerializer(user).data)


class LogoutView(APIView):
    """Flushes the caller's session so its cookie can never be reused."""

    @extend_schema(request=None, responses=LogoutSerializer, operation_id="auth_logout")
    def post(self, request):
        services.sign_out_staff(request=request._request)
        return Response({"signed_out": True})


class RevokeOwnSessionsView(APIView):
    """Invalidates all active sessions of the signed-in staff user across every device."""

    @extend_schema(
        request=None, responses=RevokeSessionsSerializer, operation_id="auth_sessions_revoke"
    )
    def post(self, request):
        services.revoke_own_sessions(
            request=request._request, actor=request.user, ip_address=client_ip(request)
        )
        return Response({"revoked": True})


@method_decorator(ensure_csrf_cookie, name="dispatch")
class MeView(APIView):
    """The signed-in staff member. Also sets the CSRF cookie the web app sends back."""

    @extend_schema(responses=MeSerializer, operation_id="me_retrieve")
    def get(self, request):
        return Response(MeSerializer(request.user).data)


class StaffListView(ListAPIView):
    """ADMIN only: list and create individual staff accounts (RF-21)."""

    permission_classes = [IsClinicAdmin]

    @extend_schema(
        parameters=[StaffListQuerySerializer, *PAGE_PARAMETERS],
        responses=paginated(StaffUserSerializer),
        operation_id="staff_list",
    )
    def get(self, request):
        query = StaffListQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        users = selectors.staff_users(**query.validated_data)
        return self.paginate(request, users, StaffUserSerializer)

    @extend_schema(
        request=StaffUserCreateSerializer,
        responses={201: StaffUserSerializer},
        operation_id="staff_create",
    )
    def post(self, request):
        data = StaffUserCreateSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        user = services.create_staff_user(
            actor=request.user, ip_address=client_ip(request), **data.validated_data
        )
        return Response(StaffUserSerializer(user).data, status=status.HTTP_201_CREATED)


class StaffDetailView(APIView):
    """ADMIN only: inspect or update a staff account (deactivated, never deleted)."""

    permission_classes = [IsClinicAdmin]

    @extend_schema(responses=StaffUserSerializer, operation_id="staff_retrieve")
    def get(self, request, user_id):
        return Response(StaffUserSerializer(selectors.get_staff_user(user_id=user_id)).data)

    @extend_schema(
        request=StaffUserUpdateSerializer,
        responses=StaffUserSerializer,
        operation_id="staff_partial_update",
    )
    def patch(self, request, user_id):
        data = StaffUserUpdateSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        user = services.update_staff_user(
            target=selectors.get_staff_user(user_id=user_id),
            actor=request.user,
            changes=data.validated_data,
            ip_address=client_ip(request),
        )
        return Response(StaffUserSerializer(user).data)


class StaffRevokeSessionsView(APIView):
    """ADMIN only: immediately invalidate all active sessions of a staff account."""

    permission_classes = [IsClinicAdmin]

    @extend_schema(
        request=None,
        responses=AdminRevokeSessionsSerializer,
        operation_id="staff_revoke_sessions",
    )
    def post(self, request, user_id):
        user = services.revoke_user_sessions(
            target=selectors.get_staff_user(user_id=user_id),
            actor=request.user,
            ip_address=client_ip(request),
        )
        return Response({"revoked": True, "user_id": user.id})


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
        try:
            calendars = services.available_google_calendars(user=request.user)
        except services.GoogleConnectionAuthorizationRequired as error:
            services.mark_google_reconnect_required(
                user=request.user, grant_version=error.grant_version
            )
            raise DomainError(
                {"code": error.code, "message": "Volte a ligar a conta Google."}
            ) from error
        return Response({"calendars": calendars})


class GoogleCalendarSelectionView(APIView):
    @extend_schema(
        request=GoogleCalendarSelectionSerializer, responses=GoogleCalendarChoicesSerializer
    )
    def put(self, request):
        serializer = GoogleCalendarSelectionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            calendars = services.select_google_calendars(
                user=request.user, calendar_ids=serializer.validated_data["calendar_ids"]
            )
        except services.GoogleConnectionAuthorizationRequired as error:
            services.mark_google_reconnect_required(
                user=request.user, grant_version=error.grant_version
            )
            raise DomainError(
                {"code": error.code, "message": "Volte a ligar a conta Google."}
            ) from error
        return Response({"calendars": calendars})
