'''
Mixins for tenant-scoped querysets and object retrieval.
Enforces the critical acceptance criterion:
"usuário de Tenant A não acessa recurso de Tenant B por ID direto."
'''

from django.http import Http404
from django.core.exceptions import PermissionDenied


class TenantScopedQuerySetMixin:
    '''
    Ensures every CBV query is strictly scoped to request.tenant.
    Prevents data leakage and ID enumeration between tenants.
    '''

    tenant_field = 'tenant'

    def get_queryset(self):
        qs = super().get_queryset()
        tenant = getattr(self.request, 'tenant', None)
        if not tenant:
            return qs.none()

        filter_kwargs = {self.tenant_field: tenant}
        return qs.filter(**filter_kwargs)

    def get_object(self, queryset=None):
        '''
        Retrieve object ensuring it belongs strictly to request.tenant.
        Raises 404 if object ID belongs to another tenant, revealing nothing.
        '''
        if queryset is None:
            queryset = self.get_queryset()

        # Let standard get_object run on the strictly scoped queryset
        try:
            obj = super().get_object(queryset=queryset)
        except Http404:
            raise Http404('Registro não encontrado no escopo desta corretora.')

        # Double check invariant
        obj_tenant = getattr(obj, self.tenant_field, None)
        if obj_tenant and obj_tenant != self.request.tenant:
            raise Http404('Registro não encontrado no escopo desta corretora.')

        return obj

    def form_valid(self, form):
        '''
        Automatically assign request.tenant to new model instances on save.
        '''
        if hasattr(form.instance, self.tenant_field):
            setattr(form.instance, self.tenant_field, self.request.tenant)
        return super().form_valid(form)
