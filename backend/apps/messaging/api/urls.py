from django.urls import path

from . import views

urlpatterns = [
    path("conversations", views.InboxView.as_view()),
    path("conversations/unread", views.UnreadView.as_view()),
    path("conversations/<uuid:conversation_id>/messages", views.ConversationMessagesView.as_view()),
    path("conversations/<uuid:conversation_id>/read", views.MarkReadView.as_view()),
    path("channel-identities/review", views.IdentityReviewView.as_view()),
    path("channel-identities/<uuid:identity_id>/link", views.LinkIdentityView.as_view()),
    path("channel-identities/<uuid:identity_id>/unlink", views.UnlinkIdentityView.as_view()),
    path("messages/<uuid:message_id>/classify", views.ClassifyReplyView.as_view()),
    path("webhooks/meta/<str:source>", views.MetaWebhookView.as_view()),
]
