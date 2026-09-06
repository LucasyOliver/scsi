'''
URL routing for reports and exports app.
'''

from django.urls import path
from reports import views

app_name = 'reports'

urlpatterns = [
    path('', views.ReportDashboardView.as_view(), name='report_dashboard'),
    path('generate/', views.ReportGenerateView.as_view(), name='report_generate'),
    path('<uuid:pk>/download/', views.ReportDownloadView.as_view(), name='report_download'),
    path('<uuid:pk>/delete/', views.ReportDeleteView.as_view(), name='report_delete'),
    path('<uuid:pk>/status/', views.ReportStatusView.as_view(), name='report_status'),
]
