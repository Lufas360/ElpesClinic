from django.conf import settings
from django.contrib.auth import get_user_model, login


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
