from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts import selectors

from .serializers import GoogleConnectionStatusSerializer, MeSerializer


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
