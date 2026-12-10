from django.urls import path

from . import views

urlpatterns = [
    path("contacts", views.ContactListView.as_view()),
    path("contacts/export", views.ContactExportView.as_view(), name="contacts-export"),
    path("contacts/<uuid:contact_id>", views.ContactDetailView.as_view()),
    path("contacts/<uuid:contact_id>/citizen-card", views.CitizenCardView.as_view()),
    path("contacts/<uuid:contact_id>/consents", views.ConsentListView.as_view()),
    path("duplicates", views.DuplicateListView.as_view()),
    path("duplicates/<uuid:duplicate_id>/resolve", views.DuplicateResolveView.as_view()),
]
