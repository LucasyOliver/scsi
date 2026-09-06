'''
ReportJob domain model for asynchronous and synchronous report generation.
Follows PRD Sections 19.27, 34, and Sprint 9 checklist.
'''

import logging
import uuid
from django.conf import settings
from django.db import models
from django.urls import reverse
from base.models import TenantModel

logger = logging.getLogger(__name__)


class ReportType(models.TextChoices):
    '''
    Supported domain report types.
    '''
    POLICIES = 'POLICIES', 'Relatório de Apólices'
    PROPOSALS = 'PROPOSALS', 'Relatório de Propostas'
    CLAIMS = 'CLAIMS', 'Relatório de Sinistros'
    COMMISSIONS = 'COMMISSIONS', 'Relatório de Comissões e Repasses'
    CLIENTS = 'CLIENTS', 'Relatório de Clientes'
    RENEWALS = 'RENEWALS', 'Relatório de Renovações'


class ReportFormat(models.TextChoices):
    '''
    Supported export formats (PRD Section 34.1).
    '''
    CSV = 'CSV', 'CSV (Planilha / Dados)'
    PDF = 'PDF', 'PDF (Documento / Relatório)'


class ReportJobStatus(models.TextChoices):
    '''
    Lifecycle statuses for asynchronous report jobs.
    '''
    PENDING = 'PENDING', 'Pendente'
    PROCESSING = 'PROCESSING', 'Em Processamento'
    COMPLETED = 'COMPLETED', 'Concluído'
    FAILED = 'FAILED', 'Falhou'


def report_upload_path(instance, filename: str) -> str:
    '''
    Generates multi-tenant protected storage path:
    tenants/<tenant_id>/reports/<secure_storage_name>
    '''
    tenant_id = instance.tenant_id or 'shared'
    storage_name = instance.storage_name or f'{uuid.uuid4().hex}'
    return f'tenants/{tenant_id}/reports/{storage_name}'


class ReportJob(TenantModel):
    '''
    Tracks execution, parameters, and generated files for exports.
    Scoped strictly to Tenant and requested User.
    '''

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
        verbose_name='Identificador Único (UUID)'
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='report_jobs',
        verbose_name='Solicitante'
    )
    report_type = models.CharField(
        max_length=30,
        choices=ReportType.choices,
        db_index=True,
        verbose_name='Tipo de Relatório'
    )
    export_format = models.CharField(
        max_length=10,
        choices=ReportFormat.choices,
        db_index=True,
        verbose_name='Formato de Exportação'
    )
    status = models.CharField(
        max_length=20,
        choices=ReportJobStatus.choices,
        default=ReportJobStatus.PENDING,
        db_index=True,
        verbose_name='Status de Execução'
    )
    filters = models.JSONField(
        default=dict,
        blank=True,
        verbose_name='Filtros Aplicados'
    )
    file = models.FileField(
        upload_to=report_upload_path,
        max_length=500,
        null=True,
        blank=True,
        verbose_name='Arquivo Gerado'
    )
    storage_name = models.CharField(
        max_length=255,
        blank=True,
        verbose_name='Nome no Storage'
    )
    original_name = models.CharField(
        max_length=255,
        blank=True,
        verbose_name='Nome do Arquivo para Download'
    )
    file_size_bytes = models.PositiveBigIntegerField(
        null=True,
        blank=True,
        verbose_name='Tamanho em Bytes'
    )
    row_count = models.PositiveIntegerField(
        default=0,
        verbose_name='Quantidade de Registros'
    )
    task_id = models.CharField(
        max_length=255,
        blank=True,
        db_index=True,
        verbose_name='Celery Task ID'
    )
    error_message = models.TextField(
        blank=True,
        verbose_name='Mensagem de Erro'
    )
    started_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name='Iniciado em'
    )
    completed_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name='Concluído em'
    )

    class Meta(TenantModel.Meta):
        verbose_name = 'Trabalho de Relatório'
        verbose_name_plural = 'Trabalhos de Relatórios'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['tenant', 'user', 'created_at']),
            models.Index(fields=['tenant', 'status']),
            models.Index(fields=['tenant', 'report_type']),
        ]

    def __str__(self) -> str:
        return f'{self.get_report_type_display()} ({self.export_format}) - {self.get_status_display()}'

    @property
    def file_size_display(self) -> str:
        '''Formatted human-readable size.'''
        if not self.file_size_bytes:
            return '—'
        if self.file_size_bytes < 1024:
            return f'{self.file_size_bytes} B'
        elif self.file_size_bytes < 1024 * 1024:
            return f'{self.file_size_bytes / 1024:.1f} KB'
        else:
            return f'{self.file_size_bytes / (1024 * 1024):.1f} MB'

    def get_download_url(self) -> str:
        '''Returns protected download URL.'''
        return reverse('reports:report_download', kwargs={'pk': self.pk})

    def get_delete_url(self) -> str:
        '''Returns protected delete URL.'''
        return reverse('reports:report_delete', kwargs={'pk': self.pk})

    def delete(self, *args, **kwargs):
        '''
        Safely deletes the physical file upon job deletion.
        '''
        if self.file:
            try:
                self.file.delete(save=False)
            except Exception as e:
                logger.warning('Falha ao excluir arquivo de relatório %s: %s', self.pk, e)
        super().delete(*args, **kwargs)
