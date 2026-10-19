from django.conf import settings
from django.contrib.auth import get_user_model, login


def development_calendar():
    """Rebuild the fictional provider after a local process restart; never used in production."""
    from django.core.exceptions import ImproperlyConfigured

    from apps.integrations.calendar import CalendarEvent, FakeCalendar
    from apps.scheduling.models import Appointment

    if settings.APP_ENV != "development" or settings.INTEGRATIONS != "fake":
        raise ImproperlyConfigured(
            "Development calendar is only available in fake development mode."
        )
    provider = FakeCalendar()
    for row in Appointment.objects.select_related("calendar", "service").exclude(
        google_event_id=None
    ):
        provider.restore_event(
            calendar_id=row.calendar.google_calendar_id,
            request_key=row.client_request_key,
            event=CalendarEvent(
                row.google_event_id,
                row.google_etag or "",
                row.service.label if row.service_id else "Consulta",
                row.starts_at,
                row.ends_at,
                row.state == "CANCELLED",
            ),
        )
    return provider


class DevAutoLoginMiddleware:
    """Development only: sign requests in as DEV_AUTO_LOGIN_USER until TEE-7 adds sign-in.

    settings.py installs this only when APP_ENV is development and refuses it elsewhere.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not request.user.is_authenticated:
            user = (
                get_user_model()
                .objects.filter(username=settings.DEV_AUTO_LOGIN_USER, is_active=True)
                .first()
            )
            if user:
                login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        return self.get_response(request)
