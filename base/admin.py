'''
Base admin classes with strict multi-tenant scoping and authorization enforcement.
Fulfills PRD Section 17, Section 26 (RF-26), and Sprint 17.
'''

from django.contrib import admin
from django.core.exceptions import PermissionDenied


class TenantAdminMixin:
    '''
    Mixin for Django ModelAdmin and Inline classes that strictly scopes querysets,
    foreign key select options, and save hooks to the user's active/authorized tenant(s).
    Superusers retain unrestricted access for global technical administration.
    '''

    tenant_lookup = 'tenant'

    def get_user_tenants(self, request):
        '''
        Returns list of active Tenant instances available to the requesting user.
        Prefers active request.tenant if present; otherwise resolves from user memberships.
        '''
        if not hasattr(request, 'user') or not request.user.is_authenticated:
            return []

        if request.user.is_superuser:
            return None

        if hasattr(request, 'tenant') and request.tenant is not None:
            return [request.tenant]

        from tenants.models import Tenant
        return list(
            Tenant.objects.filter(
                memberships__user=request.user,
                memberships__is_active=True,
                is_active=True,
            ).distinct()
        )

    def get_queryset(self, request):
        '''
        Filters list queryset by tenant if user is not a superuser.
        '''
        qs = super().get_queryset(request)
        if request.user.is_superuser:
            return qs

        user_tenants = self.get_user_tenants(request)
        if not user_tenants:
            return qs.none()

        lookup = getattr(self, 'tenant_lookup', 'tenant')
        if hasattr(request, 'tenant') and request.tenant:
            return qs.filter(**{lookup: request.tenant})
        return qs.filter(**{f'{lookup}__in': user_tenants})

    def get_list_filter(self, request):
        '''
        Omits tenant filters for non-superusers to avoid exposing other tenant names.
        '''
        filters = super().get_list_filter(request)
        if not request.user.is_superuser:
            lookup = getattr(self, 'tenant_lookup', 'tenant')
            tenant_filters = {'tenant', 'pipeline__tenant', 'conversation__tenant', lookup}
            return [f for f in filters if f not in tenant_filters]
        return filters

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        '''
        Restricts foreign key dropdown choices to records belonging to the user's tenant.
        '''
        if not request.user.is_superuser:
            user_tenants = self.get_user_tenants(request)
            user_tenant_ids = [t.id for t in user_tenants] if user_tenants else []
            active_tenant = getattr(request, 'tenant', None)
            target_model = db_field.related_model

            if db_field.name == 'tenant' or target_model.__name__ == 'Tenant':
                if active_tenant:
                    kwargs['queryset'] = target_model.objects.filter(id=active_tenant.id)
                    kwargs['initial'] = active_tenant
                else:
                    kwargs['queryset'] = target_model.objects.filter(id__in=user_tenant_ids)
            elif hasattr(target_model, 'tenant'):
                if active_tenant:
                    kwargs['queryset'] = target_model.objects.filter(tenant=active_tenant)
                else:
                    kwargs['queryset'] = target_model.objects.filter(tenant__in=user_tenants)
            elif hasattr(target_model, 'pipeline'):
                if active_tenant:
                    kwargs['queryset'] = target_model.objects.filter(pipeline__tenant=active_tenant)
                else:
                    kwargs['queryset'] = target_model.objects.filter(pipeline__tenant__in=user_tenants)
            elif hasattr(target_model, 'conversation'):
                if active_tenant:
                    kwargs['queryset'] = target_model.objects.filter(conversation__tenant=active_tenant)
                else:
                    kwargs['queryset'] = target_model.objects.filter(conversation__tenant__in=user_tenants)

        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def _has_tenant_permission(self, request, obj=None):
        '''
        Verifies if object belongs to the user's tenant scope.
        '''
        if not hasattr(request, 'user') or not request.user.is_authenticated:
            return False
        if request.user.is_superuser or obj is None:
            return True

        from tenants.models import Tenant
        user_tenant_ids = set(
            Tenant.objects.filter(
                memberships__user=request.user,
                memberships__is_active=True,
                is_active=True,
            ).values_list('id', flat=True)
        )

        if hasattr(obj, 'tenant_id') and obj.tenant_id:
            return obj.tenant_id in user_tenant_ids
        if hasattr(obj, 'pipeline') and hasattr(obj.pipeline, 'tenant_id'):
            return obj.pipeline.tenant_id in user_tenant_ids
        if hasattr(obj, 'conversation') and hasattr(obj.conversation, 'tenant_id'):
            return obj.conversation.tenant_id in user_tenant_ids

        return True

    def has_view_permission(self, request, obj=None):
        return self._has_tenant_permission(request, obj) and super().has_view_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return self._has_tenant_permission(request, obj) and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return self._has_tenant_permission(request, obj) and super().has_delete_permission(request, obj)

    def save_model(self, request, obj, form, change):
        '''
        Automatically populates obj.tenant if missing and verifies scope authorization.
        '''
        if not request.user.is_superuser:
            user_tenants = self.get_user_tenants(request)
            user_tenant_ids = [t.id for t in user_tenants] if user_tenants else []

            if hasattr(obj, 'tenant'):
                if not getattr(obj, 'tenant_id', None):
                    obj.tenant = getattr(request, 'tenant', None) or (user_tenants[0] if user_tenants else None)
                elif obj.tenant_id not in user_tenant_ids:
                    raise PermissionDenied('Acesso negado: o tenant selecionado não pertence ao seu escopo.')
            elif hasattr(obj, 'pipeline') and hasattr(obj.pipeline, 'tenant_id'):
                if obj.pipeline.tenant_id not in user_tenant_ids:
                    raise PermissionDenied('Acesso negado: o pipeline selecionado não pertence ao seu escopo.')
            elif hasattr(obj, 'conversation') and hasattr(obj.conversation, 'tenant_id'):
                if obj.conversation.tenant_id not in user_tenant_ids:
                    raise PermissionDenied('Acesso negado: a conversa selecionada não pertence ao seu escopo.')

        super().save_model(request, obj, form, change)

    def save_formset(self, request, form, formset, change):
        '''
        Preserves tenant context across inline formset model saves.
        '''
        instances = formset.save(commit=False)
        for obj in formset.deleted_objects:
            obj.delete()
        for instance in instances:
            if not request.user.is_superuser:
                if hasattr(instance, 'tenant') and not getattr(instance, 'tenant_id', None):
                    parent = getattr(form, 'instance', None)
                    if parent and hasattr(parent, 'tenant_id') and parent.tenant_id:
                        instance.tenant = parent.tenant
                    elif hasattr(request, 'tenant') and request.tenant:
                        instance.tenant = request.tenant
            instance.save()
        formset.save_m2m()


class TenantModelAdmin(TenantAdminMixin, admin.ModelAdmin):
    '''
    Standard ModelAdmin enforcing tenant isolation for business models.
    '''
    pass


class TenantTabularInline(TenantAdminMixin, admin.TabularInline):
    '''
    TabularInline enforcing tenant isolation for inlines.
    '''
    pass


class TenantStackedInline(TenantAdminMixin, admin.StackedInline):
    '''
    StackedInline enforcing tenant isolation for inlines.
    '''
    pass
