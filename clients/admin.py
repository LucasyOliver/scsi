'''
Django admin configuration for Client model.
'''

from django.contrib import admin
from base.admin import TenantModelAdmin
from clients.models import Client


@admin.register(Client)
class ClientAdmin(TenantModelAdmin):
    list_display = ('name', 'tenant', 'person_type', 'tax_id', 'phone', 'is_active', 'created_at')
    list_filter = ('person_type', 'is_active', 'tenant')
    search_fields = ('name', 'tax_id', 'email', 'phone')
    ordering = ('name',)

