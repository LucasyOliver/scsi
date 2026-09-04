'''
Models for multi-tenant architecture and user-brokerage affiliations in SCSI.
Fulfills ADR-001, ADR-002, RF-02, RF-03, and PRD Sections 17, 18, and 19.1.
'''

import uuid
from django.conf import settings
from django.db import models
from django.utils.text import slugify
from base.models import TimeStampedModel


class TenantPlan(models.TextChoices):
    '''
    Subscription plans. In the MVP only Free is active (PRD Section 6 and RF-02).
    '''
    FREE = 'FREE', 'Plano Gratuito (Free)'
    PRO = 'PRO', 'Plano Profissional (Em breve)'
    ENTERPRISE = 'ENTERPRISE', 'Plano Empresarial (Em breve)'


class Tenant(TimeStampedModel):
    '''
    Represents an isolated insurance brokerage (corretora de seguros).
    All business data in the shared schema is scoped to a specific Tenant.
    '''

    uuid = models.UUIDField(
        default=uuid.uuid4,
        editable=False,
        unique=True,
        db_index=True,
        verbose_name='Identificador Único (UUID)'
    )
    name = models.CharField(
        max_length=255,
        verbose_name='Nome Fantasia',
        help_text='Nome comercial da corretora de seguros'
    )
    legal_name = models.CharField(
        max_length=255,
        verbose_name='Razão Social',
        help_text='Razão social registrada na Receita Federal'
    )
    tax_id = models.CharField(
        max_length=20,
        unique=True,
        db_index=True,
        verbose_name='CNPJ',
        help_text='Cadastro Nacional da Pessoa Jurídica (apenas dígitos ou formatado)'
    )
    slug = models.SlugField(
        max_length=100,
        unique=True,
        db_index=True,
        verbose_name='Slug / Identificador de URL',
        help_text='Identificador amigável em URLs'
    )
    email = models.EmailField(
        blank=True,
        verbose_name='E-mail de Contato'
    )
    phone = models.CharField(
        max_length=30,
        blank=True,
        verbose_name='Telefone de Contato'
    )
    plan = models.CharField(
        max_length=30,
        choices=TenantPlan.choices,
        default=TenantPlan.FREE,
        verbose_name='Plano de Assinatura'
    )
    is_active = models.BooleanField(
        default=True,
        db_index=True,
        verbose_name='Ativo',
        help_text='Controla se a corretora está habilitada para uso no sistema'
    )

    class Meta:
        verbose_name = 'Corretora (Tenant)'
        verbose_name_plural = 'Corretoras (Tenants)'
        ordering = ['name']
        indexes = [
            models.Index(fields=['tax_id', 'is_active']),
            models.Index(fields=['slug', 'is_active']),
        ]

    def __str__(self):
        return self.name

    def clean_tax_id(self):
        '''
        Return only numeric digits from CNPJ.
        '''
        return ''.join(c for c in self.tax_id if c.isdigit())

    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(self.name) or 'corretora'
            candidate = base_slug
            idx = 1
            while Tenant.objects.filter(slug=candidate).exclude(pk=self.pk).exists():
                candidate = f'{base_slug}-{idx}'
                idx += 1
            self.slug = candidate
        super().save(*args, **kwargs)


class TenantMembershipRole(models.TextChoices):
    '''
    Role definitions within a Tenant (PRD Section 18.3).
    '''
    OWNER = 'OWNER', 'Proprietário'
    MANAGER = 'MANAGER', 'Gerente'
    ADMIN = 'ADMIN', 'Administrador'
    AGENT = 'AGENT', 'Agente'
    PRODUCER = 'PRODUCER', 'Produtor'
    OPERATIONAL = 'OPERATIONAL', 'Operacional'


class TenantMembership(TimeStampedModel):
    '''
    Associates a CustomUser with a Tenant, assigning specific role and permissions.
    A user may belong to multiple brokerages with distinct roles (PRD Section 18.2).
    '''

    tenant = models.ForeignKey(
        Tenant,
        on_delete=models.CASCADE,
        related_name='memberships',
        verbose_name='Corretora'
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='tenant_memberships',
        verbose_name='Usuário'
    )
    role = models.CharField(
        max_length=20,
        choices=TenantMembershipRole.choices,
        default=TenantMembershipRole.OPERATIONAL,
        db_index=True,
        verbose_name='Papel / Função'
    )
    is_active = models.BooleanField(
        default=True,
        db_index=True,
        verbose_name='Vínculo Ativo',
        help_text='Indica se o acesso deste usuário a esta corretora específica está liberado'
    )

    class Meta:
        verbose_name = 'Vínculo com Corretora'
        verbose_name_plural = 'Vínculos com Corretoras'
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['tenant', 'user'],
                name='unique_tenant_user_membership'
            )
        ]
        indexes = [
            models.Index(fields=['tenant', 'user', 'is_active']),
            models.Index(fields=['tenant', 'role']),
        ]

    def __str__(self):
        return f'{self.user.email} -> {self.tenant.name} ({self.get_role_display()})'

    @property
    def is_owner(self):
        return self.role == TenantMembershipRole.OWNER

    @property
    def is_admin(self):
        return self.role in [TenantMembershipRole.OWNER, TenantMembershipRole.ADMIN]

    @property
    def is_manager(self):
        return self.role in [TenantMembershipRole.OWNER, TenantMembershipRole.MANAGER]

    @property
    def is_agent(self):
        return self.role == TenantMembershipRole.AGENT

    @property
    def is_producer(self):
        return self.role == TenantMembershipRole.PRODUCER

    @property
    def is_producer_or_agent(self):
        return self.role in [TenantMembershipRole.PRODUCER, TenantMembershipRole.AGENT]

    @property
    def is_operational(self):
        return self.role == TenantMembershipRole.OPERATIONAL
