'''
Django admin configuration for Insurance domain models.
'''

from django.contrib import admin
from base.admin import TenantModelAdmin, TenantTabularInline
from insurance.models import (
    Coverage,
    CoveredItem,
    Endorsement,
    InsuranceBranch,
    Policy,
    Proposal,
    ProposalConversionLog,
    Renewal,
)


class CoverageInline(TenantTabularInline):
    model = Coverage
    extra = 1
    exclude = ('tenant',)


class CoveredItemInline(TenantTabularInline):
    model = CoveredItem
    extra = 1
    exclude = ('tenant',)


class ProposalConversionLogInline(TenantTabularInline):
    model = ProposalConversionLog
    extra = 0
    readonly_fields = ['performed_by', 'policy', 'status_before', 'status_after', 'idempotency_key', 'created_at']
    can_delete = False
    exclude = ('tenant',)


@admin.register(InsuranceBranch)
class InsuranceBranchAdmin(TenantModelAdmin):
    list_display = ('name', 'tenant', 'code', 'is_active', 'created_at')
    list_filter = ('is_active', 'tenant')
    search_fields = ('name', 'code')
    ordering = ('name',)


@admin.register(Proposal)
class ProposalAdmin(TenantModelAdmin):
    list_display = ('number', 'tenant', 'client', 'insurer', 'branch', 'status', 'premium_amount', 'issued_at')
    list_filter = ('status', 'branch', 'insurer', 'tenant')
    search_fields = ('number', 'client__name', 'insurer__name')
    ordering = ('-issued_at',)
    inlines = [CoveredItemInline, ProposalConversionLogInline]


class EndorsementInline(TenantTabularInline):
    model = Endorsement
    extra = 0
    exclude = ('tenant',)


class RenewalInline(TenantTabularInline):
    model = Renewal
    fk_name = 'policy'
    extra = 0
    exclude = ('tenant',)


@admin.register(Policy)
class PolicyAdmin(TenantModelAdmin):
    list_display = ('policy_number', 'tenant', 'client', 'insurer', 'branch', 'status', 'start_date', 'end_date', 'premium_amount')
    list_filter = ('status', 'branch', 'insurer', 'tenant')
    search_fields = ('policy_number', 'client__name', 'insurer__name')
    ordering = ('-start_date',)
    inlines = [CoveredItemInline, EndorsementInline, RenewalInline]


@admin.register(CoveredItem)
class CoveredItemAdmin(TenantModelAdmin):
    list_display = ('description', 'tenant', 'item_type', 'proposal', 'policy', 'external_reference')
    list_filter = ('item_type', 'tenant')
    search_fields = ('description', 'external_reference')
    inlines = [CoverageInline]


@admin.register(Coverage)
class CoverageAdmin(TenantModelAdmin):
    list_display = ('name', 'tenant', 'covered_item', 'limit_amount', 'premium_amount', 'is_active')
    list_filter = ('is_active', 'tenant')
    search_fields = ('name', 'covered_item__description')


@admin.register(ProposalConversionLog)
class ProposalConversionLogAdmin(TenantModelAdmin):
    list_display = ('proposal', 'policy', 'performed_by', 'status_before', 'status_after', 'created_at')
    list_filter = ('status_before', 'status_after', 'tenant')
    search_fields = ('proposal__number', 'policy__policy_number', 'idempotency_key')


@admin.register(Endorsement)
class EndorsementAdmin(TenantModelAdmin):
    list_display = ('number', 'tenant', 'policy', 'endorsement_type', 'status', 'effective_date', 'premium_delta')
    list_filter = ('status', 'endorsement_type', 'tenant')
    search_fields = ('number', 'policy__policy_number', 'description')
    ordering = ('-effective_date',)


@admin.register(Renewal)
class RenewalAdmin(TenantModelAdmin):
    list_display = ('policy', 'tenant', 'target_date', 'status', 'owner_user', 'renewed_policy')
    list_filter = ('status', 'tenant')
    search_fields = ('policy__policy_number', 'notes')
    ordering = ('target_date',)

