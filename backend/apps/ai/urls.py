from django.urls import path

from . import views

urlpatterns = [
    path("ai/consent/", views.AIConsentView.as_view()),
    path("ai/conversations/", views.AIConversationListCreateView.as_view()),
    path("ai/conversations/<int:pk>/", views.AIConversationDetailView.as_view()),
    path("ai/conversations/<int:pk>/messages/", views.AIMessageCollectionView.as_view()),
    path(
        "ai/conversations/<int:pk>/messages/<int:message_id>/regenerate/",
        views.AIMessageRegenerateView.as_view(),
    ),
    path(
        "ai/conversations/<int:pk>/attachments/upload-intents/",
        views.AIAttachmentUploadIntentView.as_view(),
    ),
    path("ai/attachments/<int:pk>/complete/", views.AIAttachmentCompleteView.as_view()),
]
