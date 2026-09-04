'''
Insurer model for SCSI.
Manages insurance companies (seguradoras parceiras) operating within the brokerage.
Fulfills RF-05, PRD Section 19.4, and ADR-001/002.
'''

from django.db import models
from base.models import TenantModel


class Insurer(TenantModel):
    '''
    Insurance company (seguradora) partner of the brokerage.
    Scoped to Tenant.
    '''

    name = models.CharField(
        max_length=255,
        db_index=True,
        verbose_name='Nome Fantasia da Seguradora'
    )
    legal_name = models.CharField(
        max_length=255,
        blank=True,
        verbose_name='Razão Social'
    )
    tax_id = models.CharField(
        max_length=20,
        blank=True,
        db_index=True,
        verbose_name='CNPJ da Seguradora'
    )
    code = models.CharField(
        max_length=50,
        blank=True,
        db_index=True,
        verbose_name='Código SUSEP / Interno'
    )
    email = models.EmailField(
        blank=True,
        verbose_name='E-mail Operacional / Emissão'
    )
    phone = models.CharField(
        max_length=30,
        blank=True,
        verbose_name='Telefone Central / 0800'
    )
    portal_url = models.URLField(
        blank=True,
        verbose_name='Portal da Seguradora'
    )
    notes = models.TextField(
        blank=True,
        verbose_name='Observações e Procedimentos'
    )
    is_active = models.BooleanField(
        default=True,
        db_index=True,
        verbose_name='Ativa',
        help_text='Indica se a seguradora está habilitada para cotações e emissões'
    )

    class Meta(TenantModel.Meta):
        verbose_name = 'Seguradora'
        verbose_name_plural = 'Seguradoras'
        ordering = ['name']
        constraints = [
            models.UniqueConstraint(
                fields=['tenant', 'name'],
                name='unique_tenant_insurer_name'
            )
        ]
        indexes = [
            models.Index(fields=['tenant', 'name']),
            models.Index(fields=['tenant', 'tax_id']),
            models.Index(fields=['tenant', 'code']),
            models.Index(fields=['tenant', 'is_active']),
            models.Index(fields=['tenant', 'created_at']),
        ]

    def __str__(self):
        if self.code:
            return f'{self.name} ({self.code})'
        return self.name
