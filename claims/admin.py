'''
Django admin configuration for Claims domain models.
'''

from django.contrib import admin
from claims.models import Claim


@admin.register(Claim)
class ClaimAdmin(admin.ModelAdmin):
    list_display = (
        'claim_number',
        'tenant',
        'policy',
        'covered_item',
        'status',
        'event_date',
        'amount',
        'deductible_paid',
    )
    list_filter = ('status', 'tenant')
    search_fields = (
        'claim_number',
        'policy__policy_number',
        'covered_item__description',
        'description',
    )
    ordering = ('-event_date',)
