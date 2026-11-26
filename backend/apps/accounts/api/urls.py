from django.urls import path

from .views import (
    CsrfView,
    GoogleCalendarChoicesView,
    GoogleCalendarSelectionView,
    GoogleConnectionStatusView,
    GoogleOAuthCallbackView,
    GoogleOAuthStartView,
    LoginView,
    LogoutView,
    MeView,
    RevokeOwnSessionsView,
)

urlpatterns = [
    path("auth/csrf", CsrfView.as_view(), name="auth-csrf"),
    path("auth/login", LoginView.as_view(), name="auth-login"),
    path("auth/logout", LogoutView.as_view(), name="auth-logout"),
    path("auth/sessions/revoke", RevokeOwnSessionsView.as_view(), name="auth-sessions-revoke"),
    path("me", MeView.as_view(), name="me"),
    path(
        "google-calendar/connection", GoogleConnectionStatusView.as_view(), name="google-connection"
    ),
    path("google-calendar/oauth/start", GoogleOAuthStartView.as_view(), name="google-oauth-start"),
    path("google-calendar/calendars", GoogleCalendarChoicesView.as_view(), name="google-calendars"),
    path(
        "google-calendar/calendars/selection",
        GoogleCalendarSelectionView.as_view(),
        name="google-calendar-selection",
    ),
    path(
        "google-calendar/oauth/callback",
        GoogleOAuthCallbackView.as_view(),
        name="google-oauth-callback",
    ),
]
