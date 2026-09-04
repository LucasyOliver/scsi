'''
Insurance domain models for SCSI.
Sprint 3 introduces InsuranceBranch (Ramos de Seguro).
Subsequent sprints will introduce Proposal, Policy, CoveredItem, and Coverage.
Fulfills RF-06, PRD Section 19.5, and ADR-001/002.
'''

from django.db import models
from base.models import TenantModel


class InsuranceBranch(TenantModel):
    '''
    Insurance branch / segment (Ramo de Seguro) configured per tenant.
    Examples: Automóvel, Vida Individual, Saúde PME, Residencial, RC Geral.
    Scoped to Tenant.
    '''

    name = models.CharField(
        max_length=255,
        db_index=True,
        verbose_name='Nome do Ramo'
    )
    code = models.CharField(
        max_length=50,
        blank=True,
        db_index=True,
        verbose_name='Código SUSEP / Interno',
        help_text='Código oficial SUSEP ou identificador interno da corretora'
    )
    description = models.TextField(
        blank=True,
        verbose_name='Descrição do Ramo'
    )
    is_active = models.BooleanField(
        default=True,
        db_index=True,
        verbose_name='Ativo',
        help_text='Indica se este ramo está disponível para novas cotações e apólices'
    )

    class Meta(TenantModel.Meta):
        verbose_name = 'Ramo de Seguro'
        verbose_name_plural = 'Ramos de Seguro'
        ordering = ['name']
        constraints = [
            models.UniqueConstraint(
                fields=['tenant', 'name'],
                name='unique_tenant_branch_name'
            ),
            models.UniqueConstraint(
                fields=['tenant', 'code'],
                condition=models.Q(code__gt=''),
                name='unique_tenant_branch_code'
            )
        ]
        indexes = [
            models.Index(fields=['tenant', 'name']),
            models.Index(fields=['tenant', 'code']),
            models.Index(fields=['tenant', 'is_active']),
            models.Index(fields=['tenant', 'created_at']),
        ]

    def __str__(self):
        if self.code:
            return f'{self.name} ({self.code})'
        return self.name
