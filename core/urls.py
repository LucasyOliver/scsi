'''
URL configuration for core app.
'''

from django.urls import path
from core.views import health_check

app_name = 'core'

urlpatterns = [
    path('', health_check, name='health_check'),
]
