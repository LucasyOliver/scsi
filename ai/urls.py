'''
URL routing for SCSI Artificial Intelligence subsystem.
Follows PRD Sections 19.26, 21.2, 24.2, and RF-24.
'''

from django.urls import path
from ai import views

app_name = 'ai'

urlpatterns = [
    # AI Summaries (Sprint 13)
    path('summary/request/', views.RequestSummaryView.as_view(), name='summary_request'),
    path('summary/<int:pk>/status/', views.SummaryStatusView.as_view(), name='summary_status'),
    path('summary/latest/<str:content_type_model>/<int:object_id>/', views.SummaryLatestView.as_view(), name='summary_latest'),
    path('summary/card/<str:content_type_model>/<int:object_id>/', views.SummaryCardPartialView.as_view(), name='summary_card_partial'),
]
