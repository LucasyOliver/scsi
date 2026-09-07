'''
Notification model for internal alerts and async completion events (PRD Section 19.23 and 37).
'''

from django.conf import settings
from django.db import models
from django.utils import timezone
from base.models import TenantModel


class NotificationType(models.TextChoices):
    '''
    Categories of notifications (PRD Section 37.2).
    '''
    REPORT_READY = 'REPORT_READY', 'Relatório Concluído'
    REPORT_FAILED = 'REPORT_FAILED', 'Falha na Geração de Relatório'
    AI_SUMMARY_READY = 'AI_SUMMARY_READY', 'Resumo de IA Concluído'
    AI_SUMMARY_FAILED = 'AI_SUMMARY_FAILED', 'Falha no Resumo de IA'
    TASK_COMPLETED = 'TASK_COMPLETED', 'Tarefa Concluída'
    RENEWAL_ALERT = 'RENEWAL_ALERT', 'Alerta de Renovação'
    SYSTEM = 'SYSTEM', 'Aviso do Sistema'


class Notification(TenantModel):
    '''
    Internal user notification scoped to tenant and user (PRD Section 19.23).
    '''

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notifications',
        verbose_name='Destinatário'
    )
    type = models.CharField(
        max_length=30,
        choices=NotificationType.choices,
        default=NotificationType.SYSTEM,
        db_index=True,
        verbose_name='Tipo de Notificação'
    )
    title = models.CharField(
        max_length=255,
        verbose_name='Título'
    )
    message = models.TextField(
        verbose_name='Mensagem'
    )
    payload = models.JSONField(
        default=dict,
        blank=True,
        verbose_name='Dados Adicionais (Payload)'
    )
    read_at = models.DateTimeField(
        null=True,
        blank=True,
        db_index=True,
        verbose_name='Lido em'
    )

    class Meta(TenantModel.Meta):
        verbose_name = 'Notificação'
        verbose_name_plural = 'Notificações'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['tenant', 'user', 'read_at']),
            models.Index(fields=['tenant', 'created_at']),
        ]

    def __str__(self) -> str:
        status = 'Lida' if self.is_read else 'Não lida'
        return f'[{self.get_type_display()}] {self.title} ({status})'

    @property
    def is_read(self) -> bool:
        '''Returns whether this notification has been read.'''
        return self.read_at is not None

    def mark_as_read(self) -> None:
        '''Marks notification as read.'''
        if not self.is_read:
            self.read_at = timezone.now()
            self.save(update_fields=['read_at', 'updated_at'])

    def mark_as_unread(self) -> None:
        '''Marks notification as unread.'''
        if self.is_read:
            self.read_at = None
            self.save(update_fields=['read_at', 'updated_at'])

    def get_action_url(self) -> str:
        '''Returns direct action or download URL from payload if available.'''
        if isinstance(self.payload, dict):
            return self.payload.get('action_url') or self.payload.get('download_url') or ''
        return ''

    @property
    def icon_name(self) -> str:
        '''Iconify icon name matching notification type (ConcreteOS).'''
        icons = {
            NotificationType.REPORT_READY: 'solar:document-text-linear',
            NotificationType.REPORT_FAILED: 'solar:danger-circle-linear',
            NotificationType.AI_SUMMARY_READY: 'solar:magic-stick-3-linear',
            NotificationType.AI_SUMMARY_FAILED: 'solar:danger-circle-linear',
            NotificationType.TASK_COMPLETED: 'solar:check-circle-linear',
            NotificationType.RENEWAL_ALERT: 'solar:shield-warning-linear',
            NotificationType.SYSTEM: 'solar:bell-linear',
        }
        return icons.get(self.type, 'solar:bell-linear')

    @property
    def icon_style_class(self) -> str:
        '''Tailwind color styles for notification badge icon.'''
        styles = {
            NotificationType.REPORT_READY: 'bg-[#166534]/10 text-[#166534]',
            NotificationType.REPORT_FAILED: 'bg-[#D64545]/10 text-[#D64545]',
            NotificationType.AI_SUMMARY_READY: 'bg-[#4A90E2]/10 text-[#4A90E2]',
            NotificationType.AI_SUMMARY_FAILED: 'bg-[#D64545]/10 text-[#D64545]',
            NotificationType.TASK_COMPLETED: 'bg-[#166534]/10 text-[#166534]',
            NotificationType.RENEWAL_ALERT: 'bg-amber-500/10 text-amber-600',
            NotificationType.SYSTEM: 'bg-black/5 text-[#0E0E0E]',
        }
        return styles.get(self.type, 'bg-black/5 text-[#0E0E0E]')
