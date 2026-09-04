'''
Client model for SCSI.
Manages individuals (PF) and legal entities (PJ) insured by the brokerage.
Fulfills RF-04, PRD Section 19.3, and ADR-001/002.
'''

from django.db import models
from base.models import TenantModel


class PersonType(models.TextChoices):
    INDIVIDUAL = 'PF', 'Pessoa Física (PF)'
    COMPANY = 'PJ', 'Pessoa Jurídica (PJ)'


class Client(TenantModel):
    '''
    Client (tomador/segurado) of the brokerage.
    Scoped to Tenant.
    '''

    name = models.CharField(
        max_length=255,
        db_index=True,
        verbose_name='Nome Completo / Razão Social'
    )
    person_type = models.CharField(
        max_length=2,
        choices=PersonType.choices,
        default=PersonType.INDIVIDUAL,
        db_index=True,
        verbose_name='Tipo de Pessoa'
    )
    tax_id = models.CharField(
        max_length=20,
        blank=True,
        db_index=True,
        verbose_name='CPF / CNPJ',
        help_text='Cadastro de Pessoa Física ou Jurídica'
    )
    email = models.EmailField(
        blank=True,
        db_index=True,
        verbose_name='E-mail'
    )
    phone = models.CharField(
        max_length=30,
        blank=True,
        verbose_name='Telefone / WhatsApp'
    )
    birth_date = models.DateField(
        null=True,
        blank=True,
        verbose_name='Data de Nascimento / Fundação'
    )

    # Address information
    address_street = models.CharField(
        max_length=255,
        blank=True,
        verbose_name='Logradouro'
    )
    address_number = models.CharField(
        max_length=20,
        blank=True,
        verbose_name='Número'
    )
    address_complement = models.CharField(
        max_length=100,
        blank=True,
        verbose_name='Complemento'
    )
    address_neighborhood = models.CharField(
        max_length=100,
        blank=True,
        verbose_name='Bairro'
    )
    address_city = models.CharField(
        max_length=100,
        blank=True,
        db_index=True,
        verbose_name='Cidade'
    )
    address_state = models.CharField(
        max_length=2,
        blank=True,
        db_index=True,
        verbose_name='UF'
    )
    address_zip_code = models.CharField(
        max_length=10,
        blank=True,
        verbose_name='CEP'
    )

    notes = models.TextField(
        blank=True,
        verbose_name='Observações'
    )
    is_active = models.BooleanField(
        default=True,
        db_index=True,
        verbose_name='Ativo',
        help_text='Indica se o cliente está ativo na corretora'
    )

    class Meta(TenantModel.Meta):
        verbose_name = 'Cliente'
        verbose_name_plural = 'Clientes'
        ordering = ['name']
        constraints = [
            models.UniqueConstraint(
                fields=['tenant', 'tax_id'],
                condition=models.Q(tax_id__gt=''),
                name='unique_tenant_client_tax_id'
            )
        ]
        indexes = [
            models.Index(fields=['tenant', 'name']),
            models.Index(fields=['tenant', 'tax_id']),
            models.Index(fields=['tenant', 'email']),
            models.Index(fields=['tenant', 'is_active']),
            models.Index(fields=['tenant', 'created_at']),
        ]

    def __str__(self):
        if self.tax_id:
            return f'{self.name} ({self.tax_id})'
        return self.name

    @property
    def clean_tax_id(self):
        return ''.join(c for c in self.tax_id if c.isdigit())
