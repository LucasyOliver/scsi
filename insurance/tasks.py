'''
Celery asynchronous and periodic tasks for insurance domain.
Implements automated renewal checking and alerts (PRD Section 24.2, 35.1).
'''

import logging
from celery import shared_task
from django.utils import timezone
from django.urls import reverse
from core.celery_base import SCSIBaseTask
from insurance.models import Policy, PolicyStatus, Renewal, RenewalStatus
from notifications.models import NotificationType
from notifications.services import NotificationService

logger = logging.getLogger(__name__)


@shared_task(
    bind=True,
    base=SCSIBaseTask,
    name='insurance.tasks.check_upcoming_renewals_task',
    autoretry_for=(Exception,),
    retry_backoff=True,
    max_retries=3,
)
def check_upcoming_renewals_task(self, days_ahead: int = 30):
    '''
    Periodic task that checks for active policies expiring within target window (PRD 24.2).
    Automatically creates pending Renewal records and sends notifications to brokerage staff.
    '''
    today = timezone.now().date()
    target_end_date = today + timezone.timedelta(days=days_ahead)

    logger.info(
        'Iniciando verificação periódica de renovações (janela: hoje até %s, +%d dias)...',
        target_end_date,
        days_ahead
    )

    expiring_policies = Policy.objects.filter(
        status=PolicyStatus.ACTIVE,
        end_date__range=[today, target_end_date]
    ).select_related('client', 'insurer', 'branch', 'tenant')

    created_renewals = 0
    notifications_sent = 0

    for policy in expiring_policies:
        # Avoid duplicate renewal creation (idempotent per policy & tenant)
        renewal, created = Renewal.objects.get_or_create(
            tenant=policy.tenant,
            policy=policy,
            defaults={
                'target_date': policy.end_date,
                'status': RenewalStatus.PENDING,
                'notes': f'Renovação gerada automaticamente via rotina periódica ({days_ahead} dias de antecedência).'
            }
        )
        if created:
            created_renewals += 1
            # Dispatch notification to brokerage users
            first_member = policy.tenant.memberships.filter(is_active=True).select_related('user').first()
            if first_member and first_member.user:
                action_url = ''
                try:
                    action_url = reverse('insurance:policy_detail', kwargs={'pk': policy.id})
                except Exception:
                    pass

                NotificationService.notify_user(
                    tenant=policy.tenant,
                    user=first_member.user,
                    notification_type=NotificationType.RENEWAL_ALERT,
                    title=f'Alerta de Renovação: Apólice #{policy.policy_number}',
                    message=(
                        f'A apólice do cliente {policy.client.name} ({policy.branch.name} / {policy.insurer.name}) '
                        f'vence em {policy.end_date.strftime("%d/%m/%Y")}. Uma oportunidade de renovação foi aberta.'
                    ),
                    payload={
                        'policy_id': policy.id,
                        'renewal_id': renewal.id,
                        'action_url': action_url,
                    }
                )
                notifications_sent += 1

    logger.info(
        'Rotina de renovações concluída: %d renovações criadas, %d notificações enviadas.',
        created_renewals,
        notifications_sent
    )

    return {
        'status': 'success',
        'created_renewals': created_renewals,
        'notifications_sent': notifications_sent,
    }
