'''
CRM and Pipeline domain models for SCSI.
Implements Pipeline, PipelineStage, Negotiation, and NegotiationMovement (PRD Sections 19.13 - 19.16).
Enforces tenant scoping, stage integrity, and stage movement history.
'''

from decimal import Decimal
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from base.models import TenantModel


class Pipeline(TenantModel):
    '''
    Commercial sales and renewal pipeline (Funil de Vendas).
    Scoped to Tenant (PRD Section 19.13).
    '''

    name = models.CharField(
        max_length=150,
        db_index=True,
        verbose_name='Nome do Pipeline'
    )
    is_default = models.BooleanField(
        default=False,
        db_index=True,
        verbose_name='Pipeline Padrão',
        help_text='Indica se este é o pipeline exibido por padrão no CRM'
    )
    is_active = models.BooleanField(
        default=True,
        db_index=True,
        verbose_name='Ativo'
    )

    class Meta(TenantModel.Meta):
        verbose_name = 'Pipeline de Vendas'
        verbose_name_plural = 'Pipelines de Vendas'
        ordering = ['-is_default', 'name']
        constraints = [
            models.UniqueConstraint(
                fields=['tenant', 'name'],
                name='unique_tenant_pipeline_name'
            )
        ]
        indexes = [
            models.Index(fields=['tenant', 'name']),
            models.Index(fields=['tenant', 'is_default']),
            models.Index(fields=['tenant', 'is_active']),
            models.Index(fields=['tenant', 'created_at']),
        ]

    def __str__(self):
        default_badge = ' (Padrão)' if self.is_default else ''
        return f'{self.name}{default_badge}'

    def save(self, *args, **kwargs):
        if self.is_default and self.tenant_id:
            # Unset is_default on other pipelines of this tenant
            Pipeline.objects.filter(tenant=self.tenant, is_default=True).exclude(pk=self.pk).update(is_default=False)
        super().save(*args, **kwargs)


class PipelineStage(models.Model):
    '''
    Configurable stage within a Pipeline (Etapa do Funil).
    Belongs to a Pipeline and orders negotiations (PRD Section 19.14).
    '''

    pipeline = models.ForeignKey(
        Pipeline,
        on_delete=models.CASCADE,
        related_name='stages',
        verbose_name='Pipeline'
    )
    name = models.CharField(
        max_length=100,
        verbose_name='Nome da Etapa'
    )
    order = models.PositiveIntegerField(
        default=0,
        db_index=True,
        verbose_name='Ordem no Funil'
    )
    color = models.CharField(
        max_length=30,
        default='#2563EB',
        verbose_name='Cor da Etapa',
        help_text='Código hexadecimal ou token de cor (ex: #2563EB, #166534, #D97706)'
    )
    is_closed = models.BooleanField(
        default=False,
        verbose_name='Etapa de Conclusão / Fechamento',
        help_text='Indica se negociações nesta etapa são consideradas finalizadas (ganhas ou perdidas)'
    )
    is_active = models.BooleanField(
        default=True,
        verbose_name='Ativa'
    )

    class Meta:
        verbose_name = 'Etapa do Pipeline'
        verbose_name_plural = 'Etapas do Pipeline'
        ordering = ['order', 'id']
        constraints = [
            models.UniqueConstraint(
                fields=['pipeline', 'name'],
                name='unique_pipeline_stage_name'
            )
        ]
        indexes = [
            models.Index(fields=['pipeline', 'order']),
            models.Index(fields=['pipeline', 'is_active']),
        ]

    def __str__(self):
        return f'{self.pipeline.name} → {self.name} (#{self.order})'

    @property
    def tenant(self):
        return self.pipeline.tenant


class NegotiationStatus(models.TextChoices):
    '''
    Lifecycle statuses for commercial negotiations (PRD Section 19.15).
    '''
    OPEN = 'OPEN', 'Em Andamento'
    WON = 'WON', 'Ganha / Fechada'
    LOST = 'LOST', 'Perdida'
    CANCELLED = 'CANCELLED', 'Cancelada'


class Negotiation(TenantModel):
    '''
    Commercial sales or renewal opportunity in the CRM (Negociação / Oportunidade).
    Scoped to Tenant (PRD Section 19.15).
    '''

    client = models.ForeignKey(
        'clients.Client',
        on_delete=models.PROTECT,
        related_name='negotiations',
        verbose_name='Cliente / Prospect'
    )
    pipeline = models.ForeignKey(
        Pipeline,
        on_delete=models.PROTECT,
        related_name='negotiations',
        verbose_name='Pipeline'
    )
    stage = models.ForeignKey(
        PipelineStage,
        on_delete=models.PROTECT,
        related_name='negotiations',
        verbose_name='Etapa do Funil'
    )
    producer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='negotiations',
        verbose_name='Produtor / Responsável'
    )
    title = models.CharField(
        max_length=255,
        db_index=True,
        verbose_name='Título da Negociação'
    )
    value_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name='Valor Estimado (R$)',
        help_text='Valor do prêmio estimado ou capital segurado'
    )
    expected_close_date = models.DateField(
        null=True,
        blank=True,
        verbose_name='Previsão de Fechamento'
    )
    status = models.CharField(
        max_length=20,
        choices=NegotiationStatus.choices,
        default=NegotiationStatus.OPEN,
        db_index=True,
        verbose_name='Status da Negociação'
    )
    notes = models.TextField(
        blank=True,
        verbose_name='Observações / Histórico'
    )

    class Meta(TenantModel.Meta):
        verbose_name = 'Negociação'
        verbose_name_plural = 'Negociações'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['tenant', 'pipeline']),
            models.Index(fields=['tenant', 'stage']),
            models.Index(fields=['tenant', 'status']),
            models.Index(fields=['tenant', 'producer']),
            models.Index(fields=['tenant', 'client']),
            models.Index(fields=['tenant', 'expected_close_date']),
            models.Index(fields=['tenant', 'created_at']),
        ]

    def __str__(self):
        return f'{self.title} — {self.client.name} (R$ {self.value_amount})'

    def clean(self):
        '''
        Validates consistency:
        1. stage must belong to the specified pipeline.
        2. pipeline and client must belong to the same tenant.
        3. producer, if set, must belong to the tenant.
        '''
        super().clean()
        errors = {}

        if self.stage_id and self.pipeline_id:
            if self.stage.pipeline_id != self.pipeline_id:
                errors['stage'] = 'A etapa selecionada não pertence ao pipeline informado.'

        if self.tenant_id:
            if self.pipeline_id and self.pipeline.tenant_id != self.tenant_id:
                errors['pipeline'] = 'O pipeline informado pertence a outro tenant.'
            if self.client_id and self.client.tenant_id != self.tenant_id:
                errors['client'] = 'O cliente informado pertence a outro tenant.'
            if self.producer_id:
                if not self.producer.tenant_memberships.filter(tenant=self.tenant, is_active=True).exists() and not self.producer.is_superuser:
                    errors['producer'] = 'O produtor selecionado não é um membro ativo desta corretora.'

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)


class NegotiationMovement(TenantModel):
    '''
    Audit history of stage transitions for a Negotiation (Movimentação de Funil).
    Registers origin stage, destination stage, author, and timestamp (PRD Section 19.16).
    Scoped to Tenant.
    '''

    negotiation = models.ForeignKey(
        Negotiation,
        on_delete=models.CASCADE,
        related_name='movements',
        verbose_name='Negociação'
    )
    from_stage = models.ForeignKey(
        PipelineStage,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='movements_from',
        verbose_name='Etapa de Origem'
    )
    to_stage = models.ForeignKey(
        PipelineStage,
        on_delete=models.PROTECT,
        related_name='movements_to',
        verbose_name='Etapa de Destino'
    )
    moved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='negotiation_movements',
        verbose_name='Movimentado por'
    )
    moved_at = models.DateTimeField(
        default=timezone.now,
        verbose_name='Data/Hora da Movimentação'
    )

    class Meta(TenantModel.Meta):
        verbose_name = 'Movimentação de Negociação'
        verbose_name_plural = 'Movimentações de Negociação'
        ordering = ['-moved_at']
        indexes = [
            models.Index(fields=['tenant', 'negotiation']),
            models.Index(fields=['tenant', 'moved_at']),
        ]

    def __str__(self):
        from_name = self.from_stage.name if self.from_stage else 'Início'
        return f'{self.negotiation.title}: {from_name} → {self.to_stage.name} por {self.moved_by} em {self.moved_at:%d/%m/%Y %H:%M}'
