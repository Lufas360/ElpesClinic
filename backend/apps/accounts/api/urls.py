from django.urls import path

from .views import GoogleConnectionStatusView, MeView

urlpatterns = [
    path("me", MeView.as_view(), name="me"),
    path(
        "google-calendar/connection", GoogleConnectionStatusView.as_view(), name="google-connection"
    ),
]
