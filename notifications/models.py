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
