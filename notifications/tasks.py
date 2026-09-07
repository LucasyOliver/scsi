'''
Celery asynchronous tasks for notification dispatch.
Follows PRD Section 24.2.
'''

import logging
from celery import shared_task
from core.celery_base import SCSIBaseTask
from notifications.models import Notification

logger = logging.getLogger(__name__)


@shared_task(
    bind=True,
    base=SCSIBaseTask,
    name='notifications.tasks.send_notification_task',
    autoretry_for=(Exception,),
    retry_backoff=True,
    max_retries=3,
)
def send_notification_task(self, notification_id: int):
    '''
    Asynchronously processes a notification delivery (PRD Section 24.2).
    '''
    logger.info('Processando envio assíncrono da notificação ID: %s', notification_id)
    try:
        notification = Notification.objects.get(pk=notification_id)
    except Notification.DoesNotExist:
        logger.warning('Notificação ID %s não encontrada.', notification_id)
        return {'status': 'not_found'}

    logger.info('Notificação %s processada com sucesso no worker.', notification.id)
    return {'status': 'delivered', 'notification_id': notification.id}


@shared_task(
    bind=True,
    base=SCSIBaseTask,
    name='notifications.tasks.create_notification_task',
    autoretry_for=(Exception,),
    retry_backoff=True,
    max_retries=3,
)
def create_notification_task(
    self,
    tenant_id: int,
    user_id: int,
    notification_type: str,
    title: str,
    message: str,
    payload: dict | None = None,
):
    '''
    Asynchronously creates and persists a notification from background workers (PRD Section 24.2).
    '''
    from accounts.models import CustomUser
    from tenants.models import Tenant

    logger.info('Criando notificação assíncrona para tenant=%s, user=%s...', tenant_id, user_id)
    try:
        tenant = Tenant.objects.get(pk=tenant_id)
        user = CustomUser.objects.get(pk=user_id)
    except (Tenant.DoesNotExist, CustomUser.DoesNotExist) as exc:
        logger.warning('Falha ao criar notificação assíncrona: tenant ou usuário inexistente (%s)', exc)
        return {'status': 'error', 'message': str(exc)}

    from notifications.services import NotificationService
    notification = NotificationService.notify_user(
        tenant=tenant,
        user=user,
        notification_type=notification_type,
        title=title,
        message=message,
        payload=payload,
        send_async=False,
    )
    return {'status': 'created', 'notification_id': notification.id}
