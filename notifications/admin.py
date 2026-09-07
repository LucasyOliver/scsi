'''
Admin configuration for Notification model.
'''

from django.contrib import admin
from base.admin import TenantModelAdmin
from notifications.models import Notification


@admin.register(Notification)
class NotificationAdmin(TenantModelAdmin):

    '''
    Admin for internal notifications.
    '''
    list_display = ('title', 'type', 'tenant', 'user', 'is_read', 'created_at')
    list_filter = ('type', 'tenant', 'created_at')
    search_fields = ('title', 'message', 'user__email')
    readonly_fields = ('created_at', 'updated_at')
