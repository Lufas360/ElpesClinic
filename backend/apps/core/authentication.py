from drf_spectacular.extensions import OpenApiAuthenticationExtension
from rest_framework.authentication import SessionAuthentication


class StaffSessionAuthentication(SessionAuthentication):
    """Django session + CSRF. Naming a scheme makes signed-out requests 401 instead of 403."""

    def authenticate_header(self, request):
        return 'Session realm="api"'


def enforce_csrf(request) -> None:
    """Enforce CSRF on public session-creating endpoints using the shared JSON 403 error."""
    StaffSessionAuthentication().enforce_csrf(request)


class StaffSessionScheme(OpenApiAuthenticationExtension):
    """Documents the session cookie in the OpenAPI contract."""

    target_class = "apps.core.authentication.StaffSessionAuthentication"
    name = "sessionAuth"

    def get_security_definition(self, auto_schema):
        return {"type": "apiKey", "in": "cookie", "name": "sessionid"}
