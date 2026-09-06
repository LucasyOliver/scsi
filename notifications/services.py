'''
Service layer for creating, querying, and managing internal notifications.
'''

import logging
from django.utils import timezone
from notifications.models import Notification, NotificationType

logger = logging.getLogger(__name__)


class NotificationService:
    '''
    Service managing tenant-scoped internal user notifications.
    '''

    @classmethod
    def notify_user(
        cls,
        tenant,
        user,
        notification_type: str,
        title: str,
        message: str,
        payload: dict | None = None
    ) -> Notification:
        '''
        Dispatches and persists a new notification for a specific user within a tenant.
        '''
        if payload is None:
            payload = {}

        notification = Notification.objects.create(
            tenant=tenant,
            user=user,
            type=notification_type,
            title=title,
            message=message,
            payload=payload,
        )

        logger.info(
            'Notificação gerada: id=%s, user=%s, tenant=%s, tipo=%s',
            notification.pk, user.pk, tenant.pk, notification_type
        )
        return notification

    @classmethod
    def get_user_notifications(cls, tenant, user, unread_only: bool = False):
        '''
        Returns notifications query for a given user and tenant.
        '''
        qs = Notification.objects.filter(tenant=tenant, user=user)
        if unread_only:
            qs = qs.filter(read_at__isnull=True)
        return qs.order_by('-created_at')

    @classmethod
    def mark_all_as_read(cls, tenant, user) -> int:
        '''
        Marks all unread notifications of the user as read.
        '''
        now = timezone.now()
        count = Notification.objects.filter(
            tenant=tenant,
            user=user,
            read_at__isnull=True
        ).update(read_at=now, updated_at=now)
        return count
