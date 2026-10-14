from django.urls import path

from . import views

urlpatterns = [
    path("services", views.ServiceListView.as_view()),
    path("journey/board", views.BoardView.as_view()),
    path("journey/cards/<uuid:card_id>", views.CardView.as_view()),
    path("journey/cards/<uuid:card_id>/move", views.MoveCardView.as_view()),
    path("journey/cards/<uuid:card_id>/history", views.CardHistoryView.as_view()),
    path("contacts/<uuid:contact_id>/notes", views.NoteListView.as_view()),
    path("follow-ups", views.FollowUpListView.as_view()),
    path("follow-ups/<uuid:follow_up_id>/complete", views.CompleteFollowUpView.as_view()),
]
