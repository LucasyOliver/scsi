'''
Base managers and querysets for multi-tenant scoping and cross-cutting model behavior.
'''

from django.db import models


class TenantQuerySet(models.QuerySet):
    '''
    QuerySet providing standard tenant-scoping methods across all business models.
    '''

    def for_tenant(self, tenant):
        '''
        Scope query strictly to the given tenant instance or tenant ID.
        '''
        if tenant is None:
            return self.none()

        # Handle both Tenant instance and raw identifier
        tenant_id = getattr(tenant, 'id', tenant)
        return self.filter(tenant_id=tenant_id)


class TenantManager(models.Manager.from_queryset(TenantQuerySet)):
    '''
    Default manager for all tenant-scoped models.
    '''
    pass
