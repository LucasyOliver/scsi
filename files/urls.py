'''
URL patterns for the files and protected media subsystem.
'''

from django.urls import path
from files import views

app_name = 'files'

urlpatterns = [
    path('', views.AttachmentListView.as_view(), name='attachment_list'),
    path('upload/', views.AttachmentUploadView.as_view(), name='attachment_upload'),
    path('<uuid:pk>/download/', views.AttachmentDownloadView.as_view(), name='attachment_download'),
    path('<uuid:pk>/delete/', views.AttachmentDeleteView.as_view(), name='attachment_delete'),
]
