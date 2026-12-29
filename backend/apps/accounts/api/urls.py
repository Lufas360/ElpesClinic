from django.urls import path

from .views import (
    GoogleCalendarChoicesView,
    GoogleCalendarSelectionView,
    GoogleConnectionStatusView,
    GoogleOAuthCallbackView,
    GoogleOAuthStartView,
    MeView,
    StaffListView,
)

urlpatterns = [
    path("me", MeView.as_view(), name="me"),
    path("staff", StaffListView.as_view(), name="staff"),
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
