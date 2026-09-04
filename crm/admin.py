'''
Django admin configuration for CRM domain models.
'''

from django.contrib import admin
from crm.models import Negotiation, NegotiationMovement, Pipeline, PipelineStage


class PipelineStageInline(admin.TabularInline):
    model = PipelineStage
    extra = 1
    fields = ('name', 'order', 'color', 'is_closed', 'is_active')
    ordering = ('order',)


class NegotiationMovementInline(admin.TabularInline):
    model = NegotiationMovement
    extra = 0
    readonly_fields = ('from_stage', 'to_stage', 'moved_by', 'moved_at')
    can_delete = False


@admin.register(Pipeline)
class PipelineAdmin(admin.ModelAdmin):
    list_display = ('name', 'tenant', 'is_default', 'is_active', 'created_at')
    list_filter = ('is_default', 'is_active', 'tenant')
    search_fields = ('name',)
    inlines = [PipelineStageInline]


@admin.register(PipelineStage)
class PipelineStageAdmin(admin.ModelAdmin):
    list_display = ('name', 'pipeline', 'order', 'color', 'is_closed', 'is_active')
    list_filter = ('is_closed', 'is_active', 'pipeline__tenant')
    search_fields = ('name', 'pipeline__name')
    ordering = ('pipeline', 'order')


@admin.register(Negotiation)
class NegotiationAdmin(admin.ModelAdmin):
    list_display = (
        'title',
        'tenant',
        'client',
        'pipeline',
        'stage',
        'producer',
        'value_amount',
        'status',
        'expected_close_date',
    )
    list_filter = ('status', 'pipeline', 'stage', 'tenant')
    search_fields = ('title', 'client__name', 'notes')
    ordering = ('-created_at',)
    inlines = [NegotiationMovementInline]


@admin.register(NegotiationMovement)
class NegotiationMovementAdmin(admin.ModelAdmin):
    list_display = ('negotiation', 'tenant', 'from_stage', 'to_stage', 'moved_by', 'moved_at')
    list_filter = ('tenant', 'moved_at')
    search_fields = ('negotiation__title', 'moved_by__email')
    ordering = ('-moved_at',)
