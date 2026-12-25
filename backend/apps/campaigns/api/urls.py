from django.urls import path

from . import views

urlpatterns = [
    path("campaigns", views.CampaignListView.as_view()),
    path("campaigns/summary", views.CampaignSummaryView.as_view()),
    path("campaigns/ads", views.AdCampaignListView.as_view()),
    path("campaigns/ads/metrics", views.AdMetricsView.as_view()),
    path("campaigns/ads/<str:campaign_id>", views.AdCampaignView.as_view()),
    path("leads", views.LeadView.as_view()),
]
