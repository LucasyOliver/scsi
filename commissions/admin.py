'''
Django admin registration for commissions domain entities.
'''

from django.contrib import admin
from commissions.models import Agent, Commission, CommissionRule, CommissionSettlement, Producer


class ProducerInline(admin.TabularInline):
    model = Producer
    extra = 0
    fields = ('name', 'tax_id', 'email', 'phone', 'is_active')


class CommissionSettlementInline(admin.TabularInline):
    model = CommissionSettlement
    extra = 0
    fields = ('producer', 'agent', 'basis_amount', 'percentage', 'settlement_amount', 'status', 'approved_by')
    readonly_fields = ('approved_by', 'approved_at', 'paid_at')


@admin.register(Agent)
class AgentAdmin(admin.ModelAdmin):
    list_display = ('name', 'tenant', 'person_type', 'tax_id', 'email', 'phone', 'is_active')
    list_filter = ('tenant', 'person_type', 'is_active')
    search_fields = ('name', 'tax_id', 'email')
    inlines = [ProducerInline]


@admin.register(Producer)
class ProducerAdmin(admin.ModelAdmin):
    list_display = ('name', 'tenant', 'agent', 'tax_id', 'email', 'phone', 'is_active')
    list_filter = ('tenant', 'is_active', 'agent')
    search_fields = ('name', 'tax_id', 'email')


@admin.register(CommissionRule)
class CommissionRuleAdmin(admin.ModelAdmin):
    list_display = ('name', 'tenant', 'insurer', 'branch', 'producer', 'agent', 'base_type', 'percentage', 'priority', 'is_active')
    list_filter = ('tenant', 'base_type', 'is_active', 'insurer', 'branch')
    search_fields = ('name',)


@admin.register(Commission)
class CommissionAdmin(admin.ModelAdmin):
    list_display = ('id', 'policy', 'tenant', 'producer', 'agent', 'source_amount', 'percentage', 'commission_amount', 'status', 'calculated_at')
    list_filter = ('tenant', 'status', 'calculated_at')
    search_fields = ('policy__policy_number', 'producer__name', 'agent__name')
    inlines = [CommissionSettlementInline]


@admin.register(CommissionSettlement)
class CommissionSettlementAdmin(admin.ModelAdmin):
    list_display = ('id', 'commission', 'tenant', 'producer', 'agent', 'basis_amount', 'percentage', 'settlement_amount', 'status', 'approved_by', 'paid_at')
    list_filter = ('tenant', 'status', 'paid_at')
    search_fields = ('commission__policy__policy_number', 'producer__name', 'agent__name')
