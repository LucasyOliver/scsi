'''
Django Admin integration for SCSI Artificial Intelligence subsystem.
'''

from django.contrib import admin
from base.admin import TenantModelAdmin
from ai.models import AIAuditLog, AIConversation, AIMessage, AISummary


@admin.register(AIAuditLog)
class AIAuditLogAdmin(TenantModelAdmin):
    list_display = ['id', 'tool_name', 'tenant', 'user', 'success', 'execution_time_ms', 'trace_id', 'created_at']
    list_filter = ['tool_name', 'success', 'created_at', 'tenant']
    search_fields = ['tool_name', 'trace_id', 'error_message']
    readonly_fields = ['tenant', 'user', 'tool_name', 'tool_params', 'execution_time_ms', 'success', 'error_message', 'trace_id', 'created_at']


@admin.register(AIConversation)
class AIConversationAdmin(TenantModelAdmin):
    list_display = ['id', 'title', 'tenant', 'user', 'status', 'graph_version', 'created_at', 'updated_at']
    list_filter = ['status', 'graph_version', 'created_at', 'tenant']
    search_fields = ['title', 'user__email']


@admin.register(AIMessage)
class AIMessageAdmin(TenantModelAdmin):
    tenant_lookup = 'conversation__tenant'
    list_display = ['id', 'conversation', 'role', 'tool_name', 'created_at']
    list_filter = ['role', 'created_at']
    search_fields = ['content', 'tool_name']


@admin.register(AISummary)
class AISummaryAdmin(TenantModelAdmin):
    list_display = ['id', 'summary_type', 'tenant', 'content_type', 'object_id', 'status', 'model_name', 'generated_at']
    list_filter = ['summary_type', 'status', 'model_name', 'tenant']
    search_fields = ['content', 'task_id', 'error_code']

