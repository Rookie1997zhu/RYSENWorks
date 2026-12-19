from django.urls import path

from . import views

urlpatterns = [
    path("", views.AnnouncementListView.as_view()),
    path("popup/", views.PopupView.as_view()),
    path("unread-count/", views.UnreadCountView.as_view()),
    path("hide/", views.HideView.as_view()),
    path("<int:pk>/", views.AnnouncementDetailView.as_view()),
    path("<int:pk>/read/", views.ReadView.as_view()),
    path("<int:pk>/translate/", views.TranslateView.as_view()),
    path("manage/", views.ManageListView.as_view()),
    path("manage/images/", views.ImageUploadView.as_view()),
    path("manage/<int:pk>/", views.ManageDetailView.as_view()),
    path("manage/<int:pk>/attachments/", views.AttachmentUploadView.as_view()),
    path("manage/attachments/<int:pk>/", views.AttachmentDeleteView.as_view()),
    path("attachments/<int:pk>/download/", views.AttachmentDownloadView.as_view()),
]
