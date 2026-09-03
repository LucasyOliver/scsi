'''
Permissions and authorization mixins for multi-tenant and role-based access control (RBAC).
Fulfills ADR-002, PRD Section 18.3, and docs/permissions_matrix.md.
'''

from django.contrib.auth.mixins import AccessMixin
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from tenants.models import TenantMembershipRole


def user_has_tenant_role(user, tenant, allowed_roles):
    '''
    Verify if user has any of the allowed roles in the given tenant.
    '''
    if not user.is_authenticated or not tenant:
        return False
    if user.is_superuser:
        return True
    membership = user.tenant_memberships.filter(
        tenant=tenant,
        is_active=True,
        tenant__is_active=True
    ).first()
    if not membership:
        return False
    return membership.role in allowed_roles


class TenantRequiredMixin(AccessMixin):
    '''
    Verifies that request has an authenticated user and an active tenant context.
    If not authenticated, redirects to login.
    If authenticated but without active tenant, redirects to onboarding or raises 403.
    '''

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()

        if not getattr(request, 'tenant', None):
            # If user has no active brokerage at all, redirect to brokerage creation/onboarding
            return redirect('tenants:onboarding')

        return super().dispatch(request, *args, **kwargs)


class RoleRequiredMixin(TenantRequiredMixin):
    '''
    Verifies that the user's role in the active tenant is in allowed_roles.
    '''
    allowed_roles = []

    def dispatch(self, request, *args, **kwargs):
        response = super().dispatch(request, *args, **kwargs)
        if hasattr(response, 'status_code') and response.status_code in [301, 302]:
            return response

        membership = getattr(request, 'tenant_membership', None)
        if request.user.is_superuser:
            return super(TenantRequiredMixin, self).dispatch(request, *args, **kwargs)

        if not membership or membership.role not in self.allowed_roles:
            raise PermissionDenied('Você não possui permissão para executar esta ação nesta corretora.')

        return super(TenantRequiredMixin, self).dispatch(request, *args, **kwargs)


class OwnerRequiredMixin(RoleRequiredMixin):
    '''
    Requires OWNER role in the active tenant.
    '''
    allowed_roles = [TenantMembershipRole.OWNER]


class AdminRequiredMixin(RoleRequiredMixin):
    '''
    Requires OWNER or ADMIN role in the active tenant.
    '''
    allowed_roles = [TenantMembershipRole.OWNER, TenantMembershipRole.ADMIN]


class ManagerRequiredMixin(RoleRequiredMixin):
    '''
    Requires OWNER, MANAGER, or ADMIN role in the active tenant.
    '''
    allowed_roles = [
        TenantMembershipRole.OWNER,
        TenantMembershipRole.MANAGER,
        TenantMembershipRole.ADMIN,
    ]
