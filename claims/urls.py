'''
URL configuration for the Claims app.
'''

from django.urls import path
from claims.views import (
    ClaimCreateView,
    ClaimDeleteView,
    ClaimDetailView,
    ClaimListView,
    ClaimUpdateView,
)

app_name = 'claims'

urlpatterns = [
    path('', ClaimListView.as_view(), name='claim_list'),
    path('create/', ClaimCreateView.as_view(), name='claim_create'),
    path('<int:pk>/', ClaimDetailView.as_view(), name='claim_detail'),
    path('<int:pk>/edit/', ClaimUpdateView.as_view(), name='claim_update'),
    path('<int:pk>/delete/', ClaimDeleteView.as_view(), name='claim_delete'),
]
