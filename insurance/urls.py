'''
URL configuration for insurance app.
'''

from django.urls import path
from insurance import views

app_name = 'insurance'

urlpatterns = [
    path('branches/', views.InsuranceBranchListView.as_view(), name='branch_list'),
    path('branches/new/', views.InsuranceBranchCreateView.as_view(), name='branch_create'),
    path('branches/<int:pk>/', views.InsuranceBranchDetailView.as_view(), name='branch_detail'),
    path('branches/<int:pk>/edit/', views.InsuranceBranchUpdateView.as_view(), name='branch_update'),
    path('branches/<int:pk>/delete/', views.InsuranceBranchDeleteView.as_view(), name='branch_delete'),
]
