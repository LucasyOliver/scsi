'''
Django Admin integration for Attachment model.
'''

from django.contrib import admin
from base.admin import TenantModelAdmin
from files.models import Attachment


@admin.register(Attachment)
class AttachmentAdmin(TenantModelAdmin):

    '''
    Admin view for Attachment with audit fields.
    '''

    list_display = (
        'original_name',
        'content_type',
        'object_id',
        'tenant',
        'mime_type',
        'size_display',
        'uploaded_by',
        'created_at',
    )
    list_filter = ('tenant', 'content_type', 'created_at')
    search_fields = ('original_name', 'storage_name', 'checksum', 'description')
    readonly_fields = (
        'id',
        'storage_name',
        'size_bytes',
        'checksum',
        'created_at',
        'updated_at',
    )
