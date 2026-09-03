'''
Base abstract models for SCSI domain entities.
'''

from django.db import models
from base.managers import TenantManager


class TimeStampedModel(models.Model):
    '''
    Abstract base model providing self-updating created_at and updated_at fields.
    Mandatory for all business entities (PRD Section 19 and DoD 7).
    '''

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name='Criado em',
        help_text='Data e hora de criação do registro'
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name='Atualizado em',
        help_text='Data e hora da última atualização do registro'
    )

    class Meta:
        abstract = True
        ordering = ['-created_at']


class TenantModel(TimeStampedModel):
    '''
    Abstract model for all entities belonging to a tenant (brokerage).
    Enforces tenant scoping, indexing, and cascade rules across the system.
    '''

    tenant = models.ForeignKey(
        'tenants.Tenant',
        on_delete=models.CASCADE,
        related_name='%(app_label)s_%(class)s_set',
        db_index=True,
        verbose_name='Corretora (Tenant)',
        help_text='Corretora proprietária deste registro'
    )

    objects = TenantManager()

    class Meta:
        abstract = True
        indexes = [
            models.Index(fields=['tenant', 'created_at']),
        ]
