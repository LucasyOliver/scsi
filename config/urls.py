'''
URL configuration for SCSI (Sistema de Gestão para Corretora de Seguros Inteligente).
'''

from django.contrib import admin
from django.urls import include, path
from core.views import health_check

urlpatterns = [
    # Database-free healthcheck endpoint (PRD Section 30)
    path('health/', health_check, name='health_check'),
    path('admin/', admin.site.urls),
]
