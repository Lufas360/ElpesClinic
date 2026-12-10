from django.contrib import admin
from django.urls import include, path

from apps.core.views import ContractDocsView, ContractView, health

# Every domain app adds its api/urls.py here, under /api/v1/ (R-ARCH-API).
api_v1 = [
    path("", include("apps.core.api.urls")),
    path("", include("apps.accounts.api.urls")),
    path("", include("apps.contacts.api.urls")),
    path("", include("apps.journey.api.urls")),
    path("", include("apps.scheduling.api.urls")),
    path("", include("apps.messaging.api.urls")),
    path("", include("apps.campaigns.api.urls")),
]

handler404 = "apps.core.views.not_found"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health", health, name="health"),
    path("api/v1/", include(api_v1)),
]

# The contract and its browsable docs, for signed-in staff (SPECTACULAR_SETTINGS.SERVE_PERMISSIONS).
urlpatterns += [
    path("api/v1/schema", ContractView.as_view(), name="schema"),
    path("api/v1/docs", ContractDocsView.as_view(url_name="schema"), name="docs"),
]
