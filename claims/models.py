'''
Claims domain models for SCSI.
Implements Claim management, lifecycle status, and strict validation
linking claims strictly to a CoveredItem belonging to the specified Policy
and within the same Tenant (PRD Section 19.10 and Sprint 5).
'''

from decimal import Decimal
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from base.models import TenantModel


class ClaimStatus(models.TextChoices):
    '''
    Lifecycle statuses for insurance claims (Sinistros) under Brazilian market practices.
    '''
    OPEN = 'OPEN', 'Aberto / Notificado'
    UNDER_REVIEW = 'UNDER_REVIEW', 'Em Análise / Regulação'
    APPROVED = 'APPROVED', 'Aprovado / Aguardando Indenização'
    PAID = 'PAID', 'Indenizado / Concluído'
    REJECTED = 'REJECTED', 'Recusado / Negado'
    CLOSED = 'CLOSED', 'Encerrado sem Indenização'


class Claim(TenantModel):
    '''
    Insurance Claim (Sinistro).
    Represents an occurrence/loss reported against an active insurance policy and a specific covered item.
    Enforces that covered_item belongs to policy, and both belong to the same tenant.
    Scoped to Tenant.
    '''

    policy = models.ForeignKey(
        'insurance.Policy',
        on_delete=models.PROTECT,
        related_name='claims',
        verbose_name='Apólice'
    )
    covered_item = models.ForeignKey(
        'insurance.CoveredItem',
        on_delete=models.PROTECT,
        related_name='claims',
        verbose_name='Item Coberto Sinistrado'
    )
    claim_number = models.CharField(
        max_length=50,
        db_index=True,
        verbose_name='Número do Sinistro'
    )
    status = models.CharField(
        max_length=20,
        choices=ClaimStatus.choices,
        default=ClaimStatus.OPEN,
        db_index=True,
        verbose_name='Status do Sinistro'
    )
    event_date = models.DateField(
        verbose_name='Data do Sinistro / Evento'
    )
    reported_at = models.DateTimeField(
        default=timezone.now,
        verbose_name='Data/Hora do Aviso de Sinistro'
    )
    description = models.TextField(
        verbose_name='Descrição do Ocorrido / Dinâmica do Sinistro'
    )
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name='Valor Estimado / Indenização (R$)',
        help_text='Estimativa inicial de perda ou valor final indenizado'
    )
    deductible_paid = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name='Franquia Paga (R$)',
        help_text='Valor da franquia desembolsada pelo segurado, se aplicável'
    )
    notes = models.TextField(
        blank=True,
        verbose_name='Observações Internas / Acompanhamento'
    )

    class Meta(TenantModel.Meta):
        verbose_name = 'Sinistro'
        verbose_name_plural = 'Sinistros'
        ordering = ['-event_date', '-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['tenant', 'claim_number'],
                name='unique_tenant_claim_number'
            )
        ]
        indexes = [
            models.Index(fields=['tenant', 'claim_number']),
            models.Index(fields=['tenant', 'policy']),
            models.Index(fields=['tenant', 'covered_item']),
            models.Index(fields=['tenant', 'status']),
            models.Index(fields=['tenant', 'event_date']),
            models.Index(fields=['tenant', 'created_at']),
        ]

    def __str__(self):
        return f'Sinistro #{self.claim_number} — Apólice #{self.policy.policy_number}'

    def clean(self):
        '''
        Validates consistency:
        1. covered_item must belong to the specified policy.
        2. policy, covered_item, and claim must all belong to the same tenant.
        '''
        super().clean()
        errors = {}

        if self.covered_item_id and self.policy_id:
            # Check relation covered_item -> policy
            if self.covered_item.policy_id != self.policy_id:
                errors['covered_item'] = 'O item coberto selecionado não pertence à apólice informada.'

        if self.tenant_id:
            if self.policy_id and self.policy.tenant_id != self.tenant_id:
                errors['policy'] = 'A apólice informada pertence a outro tenant.'
            if self.covered_item_id and self.covered_item.tenant_id != self.tenant_id:
                errors['covered_item'] = 'O item coberto informado pertence a outro tenant.'

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        '''
        Enforce full_clean on save to guarantee zero invalid claim-item-policy links.
        '''
        self.full_clean()
        super().save(*args, **kwargs)
