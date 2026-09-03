'''
Middleware to resolve and enforce tenant context on incoming requests.
Fulfills ADR-002, PRD Section 17.2, and Section 17.3 (Layer 1 of Tenant Defense).
'''

from tenants.models import Tenant, TenantMembership


class TenantMiddleware:
    '''
    Resolves active Tenant and TenantMembership for authenticated requests.
    Validates that user actually possesses an active membership in the selected tenant.
    Attaches `request.tenant` and `request.tenant_membership`.
    '''

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.tenant = None
        request.tenant_membership = None

        if hasattr(request, 'user') and request.user.is_authenticated:
            self._resolve_tenant(request)

        return self.get_response(request)

    def _resolve_tenant(self, request):
        user = request.user

        # 1. Check session for stored active tenant ID
        session_tenant_id = request.session.get('active_tenant_id')
        membership = None

        if session_tenant_id:
            membership = TenantMembership.objects.filter(
                user=user,
                tenant_id=session_tenant_id,
                is_active=True,
                tenant__is_active=True
            ).select_related('tenant').first()

        # 2. If no valid membership from session, pick user's first active membership
        if not membership:
            membership = TenantMembership.objects.filter(
                user=user,
                is_active=True,
                tenant__is_active=True
            ).select_related('tenant').order_by('created_at').first()

            if membership:
                request.session['active_tenant_id'] = str(membership.tenant.id)

        # 3. Superuser fallback (allows technical staff to inspect tenants)
        if not membership and user.is_superuser and session_tenant_id:
            tenant = Tenant.objects.filter(id=session_tenant_id, is_active=True).first()
            if tenant:
                request.tenant = tenant
                request.tenant_membership = None
                return

        if membership:
            request.tenant = membership.tenant
            request.tenant_membership = membership
