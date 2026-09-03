'''
Context processors providing active tenant context to templates.
'''

from tenants.models import TenantMembership


def tenant_context(request):
    '''
    Injects active tenant, membership, and list of available brokerages into template context.
    '''
    tenant = getattr(request, 'tenant', None)
    membership = getattr(request, 'tenant_membership', None)
    user_memberships = []

    if hasattr(request, 'user') and request.user.is_authenticated:
        user_memberships = TenantMembership.objects.filter(
            user=request.user,
            is_active=True,
            tenant__is_active=True
        ).select_related('tenant')

    return {
        'active_tenant': tenant,
        'tenant_membership': membership,
        'user_memberships': user_memberships,
    }
