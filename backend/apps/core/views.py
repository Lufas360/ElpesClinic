from django.db import connection
from django.http import JsonResponse
from django.views.decorators.http import require_GET
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView


@require_GET
def health(request):
    """Public liveness check: reports whether the database answers."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        database = "ok"
    except Exception:
        database = "unavailable"
    status = 200 if database == "ok" else 503
    return JsonResponse(
        {"status": "ok" if status == 200 else "degraded", "database": database}, status=status
    )


def not_found(request, exception=None):
    """Unknown URLs answer in the shared error format too (config.urls.handler404)."""
    return JsonResponse(
        {"error": {"code": "not_found", "message": "Não encontrado.", "details": {}}}, status=404
    )


class JsonErrorsMixin:
    """The contract views render YAML or HTML; their errors still use the shared JSON format."""

    def handle_exception(self, exc):
        response = super().handle_exception(exc)
        json = JsonResponse(response.data, status=response.status_code)
        for header in ("WWW-Authenticate",):
            if header in response:
                json[header] = response[header]
        return json


class ContractView(JsonErrorsMixin, SpectacularAPIView):
    pass


class ContractDocsView(JsonErrorsMixin, SpectacularSwaggerView):
    pass
