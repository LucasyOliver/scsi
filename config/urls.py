'''
URL configuration for SCSI (Sistema de Gestão para Corretora de Seguros Inteligente).
'''

from django.contrib import admin
from django.shortcuts import redirect
from django.urls import include, path
from core.views import health_check, LandingPageView

urlpatterns = [
    # Database-free healthcheck endpoint (PRD Section 30)
    path('health/', health_check, name='health_check'),

    # Administrative Django interface & Celery Monitoring (Sprint 11, Sprint 17)
    path('admin/celery/', include('dj_celery_panel.urls')),
    path('admin/', admin.site.urls),


    # Authentication and user accounts (Sprint 2)
    path('accounts/', include('accounts.urls')),

    # Multi-tenant and brokerage management (Sprint 2)
    path('tenants/', include('tenants.urls')),

    # Core domain entities (Sprint 3, 4, 5, 6, 7)
    path('clients/', include('clients.urls')),
    path('insurers/', include('insurers.urls')),
    path('insurance/', include('insurance.urls')),
    path('claims/', include('claims.urls')),
    path('crm/', include('crm.urls')),
    path('commissions/', include('commissions.urls')),
    path('files/', include('files.urls')),
    path('reports/', include('reports.urls')),
    path('notifications/', include('notifications.urls')),
    path('ai/', include('ai.urls')),

    # Root landing page (RF-27, Sprint 16)
    path('', LandingPageView.as_view(), name='landing'),
]

# Custom HTTP Error Handlers (Sprint 17)
handler403 = 'core.views.permission_denied_view'
handler404 = 'core.views.page_not_found_view'
handler500 = 'core.views.server_error_view'

