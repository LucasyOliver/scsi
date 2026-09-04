'''
Django admin configuration for InsuranceBranch model.
'''

from django.contrib import admin
from insurance.models import InsuranceBranch


@admin.register(InsuranceBranch)
class InsuranceBranchAdmin(admin.ModelAdmin):
    list_display = ('name', 'tenant', 'code', 'is_active', 'created_at')
    list_filter = ('is_active', 'tenant')
    search_fields = ('name', 'code')
    ordering = ('name',)
