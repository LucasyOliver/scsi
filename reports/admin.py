'''
Admin configuration for ReportJob model.
'''

from django.contrib import admin
from base.admin import TenantModelAdmin
from reports.models import ReportJob


@admin.register(ReportJob)
class ReportJobAdmin(TenantModelAdmin):

    '''
    Admin view for asynchronous report jobs.
    '''
    list_display = (
        'report_type',
        'export_format',
        'status',
        'tenant',
        'user',
        'row_count',
        'file_size_display',
        'created_at',
    )
    list_filter = ('report_type', 'export_format', 'status', 'tenant', 'created_at')
    search_fields = ('original_name', 'storage_name', 'task_id', 'user__email')
    readonly_fields = ('id', 'created_at', 'updated_at', 'started_at', 'completed_at')
