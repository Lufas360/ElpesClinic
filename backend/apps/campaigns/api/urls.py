from django.urls import path

from . import views

urlpatterns = [
    path("campaigns", views.CampaignListView.as_view()),
    path("campaigns/summary", views.CampaignSummaryView.as_view()),
    path("leads", views.LeadView.as_view()),
]
