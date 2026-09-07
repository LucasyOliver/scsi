'''
Django admin configuration for Tenant and TenantMembership models with tenant scoping.
'''

from django.contrib import admin
from tenants.models import Tenant, TenantMembership


class TenantMembershipInline(admin.TabularInline):
    model = TenantMembership
    extra = 1
    autocomplete_fields = ['user']

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if not request.user.is_superuser and db_field.name == 'tenant':
            user_tenants = Tenant.objects.filter(
                memberships__user=request.user,
                memberships__is_active=True,
                is_active=True,
            )
            kwargs['queryset'] = user_tenants
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


@admin.register(Tenant)
class TenantAdmin(admin.ModelAdmin):
    list_display = ('name', 'legal_name', 'tax_id', 'slug', 'plan', 'is_active', 'created_at')
    list_filter = ('is_active', 'plan')
    search_fields = ('name', 'legal_name', 'tax_id', 'slug')
    prepopulated_fields = {'slug': ('name',)}
    inlines = [TenantMembershipInline]

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if request.user.is_superuser:
            return qs
        return qs.filter(memberships__user=request.user, memberships__is_active=True, is_active=True).distinct()

    def has_view_permission(self, request, obj=None):
        if request.user.is_superuser or obj is None:
            return super().has_view_permission(request, obj)
        return obj.memberships.filter(user=request.user, is_active=True).exists() and super().has_view_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        if request.user.is_superuser or obj is None:
            return super().has_change_permission(request, obj)
        return obj.memberships.filter(user=request.user, is_active=True).exists() and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        if request.user.is_superuser:
            return super().has_delete_permission(request, obj)
        return False  # Only technical superusers can delete tenants directly from admin


@admin.register(TenantMembership)
class TenantMembershipAdmin(admin.ModelAdmin):
    list_display = ('user', 'tenant', 'role', 'is_active', 'created_at')
    list_filter = ('role', 'is_active', 'tenant')
    search_fields = ('user__email', 'tenant__name')

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if request.user.is_superuser:
            return qs
        return qs.filter(tenant__memberships__user=request.user, tenant__memberships__is_active=True, is_active=True).distinct()

    def get_list_filter(self, request):
        filters = super().get_list_filter(request)
        if not request.user.is_superuser:
            return [f for f in filters if f != 'tenant']
        return filters

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if not request.user.is_superuser:
            if db_field.name == 'tenant':
                user_tenants = Tenant.objects.filter(
                    memberships__user=request.user,
                    memberships__is_active=True,
                    is_active=True,
                )
                kwargs['queryset'] = user_tenants
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def has_view_permission(self, request, obj=None):
        if request.user.is_superuser or obj is None:
            return super().has_view_permission(request, obj)
        return obj.tenant.memberships.filter(user=request.user, is_active=True).exists() and super().has_view_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        if request.user.is_superuser or obj is None:
            return super().has_change_permission(request, obj)
        return obj.tenant.memberships.filter(user=request.user, is_active=True).exists() and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        if request.user.is_superuser or obj is None:
            return super().has_delete_permission(request, obj)
        return obj.tenant.memberships.filter(user=request.user, is_active=True).exists() and super().has_delete_permission(request, obj)

