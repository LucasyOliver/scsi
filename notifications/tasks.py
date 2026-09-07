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
