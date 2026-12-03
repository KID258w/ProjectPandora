from django.urls import path

from . import views

urlpatterns = [
    path("admin/attachments/upload-intents/", views.AdminUploadIntentView.as_view()),
    path("admin/attachments/<int:pk>/complete/", views.AdminUploadCompleteView.as_view()),
    path("admin/attachments/<int:pk>/download-url/", views.AdminAttachmentDownloadView.as_view()),
    path("app/attachments/upload-intents/", views.AppUploadIntentView.as_view()),
    path("app/attachments/<int:pk>/complete/", views.AppUploadCompleteView.as_view()),
    path("app/attachments/<int:pk>/download-url/", views.AppAttachmentDownloadView.as_view()),
]
