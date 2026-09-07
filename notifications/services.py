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
        payload: dict | None = None,
        send_async: bool = False,
    ) -> Notification | None:
        '''
        Dispatches and persists a new notification for a specific user within a tenant.
        Optionally offloads to Celery task if send_async=True (PRD Section 24.2, 37.2).
        '''
        if payload is None:
            payload = {}

        if send_async:
            from notifications.tasks import create_notification_task
            create_notification_task.delay(
                tenant_id=tenant.id,
                user_id=user.id,
                notification_type=notification_type,
                title=title,
                message=message,
                payload=payload,
            )
            return None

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
    def get_user_notifications(cls, tenant, user, unread_only: bool = False, notification_type: str | None = None):
        '''
        Returns notifications query for a given user and tenant with optional filtering.
        '''
        qs = Notification.objects.filter(tenant=tenant, user=user)
        if unread_only:
            qs = qs.filter(read_at__isnull=True)
        if notification_type:
            qs = qs.filter(type=notification_type)
        return qs.order_by('-created_at')

    @classmethod
    def mark_as_read(cls, notification_id: int, tenant, user) -> bool:
        '''
        Marks a specific notification as read.
        '''
        notification = Notification.objects.filter(
            pk=notification_id,
            tenant=tenant,
            user=user,
        ).first()
        if not notification:
            return False
        notification.mark_as_read()
        return True

    @classmethod
    def mark_as_unread(cls, notification_id: int, tenant, user) -> bool:
        '''
        Marks a specific notification as unread.
        '''
        notification = Notification.objects.filter(
            pk=notification_id,
            tenant=tenant,
            user=user,
        ).first()
        if not notification:
            return False
        notification.mark_as_unread()
        return True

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
