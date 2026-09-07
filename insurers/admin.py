'''
Django admin configuration for Insurer model.
'''

from django.contrib import admin
from base.admin import TenantModelAdmin
from insurers.models import Insurer


@admin.register(Insurer)
class InsurerAdmin(TenantModelAdmin):
    list_display = ('name', 'tenant', 'code', 'tax_id', 'phone', 'is_active', 'created_at')
    list_filter = ('is_active', 'tenant')
    search_fields = ('name', 'legal_name', 'tax_id', 'code')
    ordering = ('name',)

