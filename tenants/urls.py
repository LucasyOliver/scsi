'''
URL configuration for tenants app.
'''

from django.urls import path
from tenants import views

app_name = 'tenants'

urlpatterns = [
    path('dashboard/', views.TenantDashboardView.as_view(), name='dashboard'),
    path('onboarding/', views.OnboardingView.as_view(), name='onboarding'),
    path('switch/<int:tenant_id>/', views.TenantSwitchView.as_view(), name='switch'),

    # User Management within Tenant (RF-03)
    path('users/', views.TenantUserListView.as_view(), name='user_list'),
    path('users/invite/', views.TenantUserInviteView.as_view(), name='user_invite'),
    path('users/<int:pk>/edit/', views.TenantUserUpdateRoleView.as_view(), name='user_edit'),
]
