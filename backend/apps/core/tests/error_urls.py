"""Test-only routes that raise each kind of error through the real API stack."""

from django.urls import path
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.errors import ConflictError, DomainError
from apps.core.permissions import IsClinicAdmin


class NameSerializer(serializers.Serializer):
    name = serializers.CharField()


class Echo(APIView):
    def post(self, request):
        serializer = NameSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(serializer.validated_data)


class Fails(APIView):
    errors = {
        "boom": RuntimeError("phone +351 900 000 000 leaked"),
        "todo": NotImplementedError(),
        "conflict": ConflictError(),
        "rule": DomainError({"code": "stage_locked", "message": "Etapa bloqueada."}),
        "coded": DomainError("Etapa bloqueada.", code="stage_locked"),
    }

    def get(self, request, kind):
        raise self.errors[kind]


class Leaky(APIView):
    def get(self, request):
        raise ValueError("email ana@exemplo.pt is invalid")  # the literal is on the raise line


class AdminOnly(APIView):
    permission_classes = [IsClinicAdmin]

    def get(self, request):
        return Response({"ok": True})


class Public(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"ok": True})


urlpatterns = [
    path("echo", Echo.as_view()),
    path("fails/<str:kind>", Fails.as_view()),
    path("public", Public.as_view()),
    path("leaky", Leaky.as_view()),
    path("admin-only", AdminOnly.as_view()),
]
