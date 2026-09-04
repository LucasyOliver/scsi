'''
Insurance domain models for SCSI.
Implements Proposal, Policy, CoveredItem, Coverage, InsuranceBranch, and Conversion History.
Fulfills RF-06, RF-07, RF-08, RF-09, RF-10, RF-11, and PRD Sections 19.5 - 19.9.
'''

from decimal import Decimal
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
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


class ProposalStatus(models.TextChoices):
    '''
    Lifecycle statuses for commercial insurance proposals (PRD Section 19.6).
    '''
    DRAFT = 'DRAFT', 'Rascunho'
    SUBMITTED = 'SUBMITTED', 'Enviada à Seguradora'
    QUOTED = 'QUOTED', 'Cotada'
    ACCEPTED = 'ACCEPTED', 'Aprovada / Elegível'
    CONVERTED = 'CONVERTED', 'Convertida em Apólice'
    CANCELLED = 'CANCELLED', 'Cancelada'
    REJECTED = 'REJECTED', 'Recusada'


class Proposal(TenantModel):
    '''
    Commercial insurance proposal (cotação / proposta comercial).
    Can be converted into an official Policy (RF-10).
    Scoped to Tenant.
    '''

    client = models.ForeignKey(
        'clients.Client',
        on_delete=models.PROTECT,
        related_name='proposals',
        verbose_name='Cliente / Segurado'
    )
    insurer = models.ForeignKey(
        'insurers.Insurer',
        on_delete=models.PROTECT,
        related_name='proposals',
        verbose_name='Seguradora'
    )
    branch = models.ForeignKey(
        InsuranceBranch,
        on_delete=models.PROTECT,
        related_name='proposals',
        verbose_name='Ramo de Seguro'
    )
    number = models.CharField(
        max_length=50,
        db_index=True,
        verbose_name='Número da Proposta'
    )
    status = models.CharField(
        max_length=20,
        choices=ProposalStatus.choices,
        default=ProposalStatus.DRAFT,
        db_index=True,
        verbose_name='Status da Proposta'
    )
    issued_at = models.DateField(
        default=timezone.now,
        verbose_name='Data de Emissão'
    )
    valid_until = models.DateField(
        null=True,
        blank=True,
        verbose_name='Validade da Proposta'
    )
    premium_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name='Prêmio Total (R$)'
    )
    insured_amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name='Importância Segurada (IS) (R$)'
    )
    notes = models.TextField(
        blank=True,
        verbose_name='Observações Comerciais'
    )
    converted_policy = models.OneToOneField(
        'insurance.Policy',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='origin_proposal',
        verbose_name='Apólice Gerada'
    )

    class Meta(TenantModel.Meta):
        verbose_name = 'Proposta'
        verbose_name_plural = 'Propostas'
        ordering = ['-issued_at', '-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['tenant', 'number'],
                name='unique_tenant_proposal_number'
            )
        ]
        indexes = [
            models.Index(fields=['tenant', 'number']),
            models.Index(fields=['tenant', 'status']),
            models.Index(fields=['tenant', 'client']),
            models.Index(fields=['tenant', 'insurer']),
            models.Index(fields=['tenant', 'branch']),
            models.Index(fields=['tenant', 'created_at']),
        ]

    def __str__(self):
        return f'Proposta #{self.number} — {self.client.name} ({self.get_status_display()})'

    @property
    def is_eligible_for_conversion(self):
        '''
        Check if proposal is eligible for conversion to policy (RF-10, UC-02).
        Can be converted if ACCEPTED or QUOTED and not yet converted.
        '''
        return self.status in [ProposalStatus.ACCEPTED, ProposalStatus.QUOTED] and not self.converted_policy_id


class PolicyStatus(models.TextChoices):
    '''
    Operational statuses for issued insurance policies (PRD Section 19.7).
    '''
    ACTIVE = 'ACTIVE', 'Em Vigor (Ativa)'
    EXPIRED = 'EXPIRED', 'Expirada / Vencida'
    CANCELLED = 'CANCELLED', 'Cancelada'
    RENEWED = 'RENEWED', 'Renovada'
    SUSPENDED = 'SUSPENDED', 'Suspensa'


class Policy(TenantModel):
    '''
    Effective insurance policy (contrato de seguro em vigor).
    Scoped to Tenant.
    '''

    client = models.ForeignKey(
        'clients.Client',
        on_delete=models.PROTECT,
        related_name='policies',
        verbose_name='Cliente / Segurado'
    )
    insurer = models.ForeignKey(
        'insurers.Insurer',
        on_delete=models.PROTECT,
        related_name='policies',
        verbose_name='Seguradora'
    )
    branch = models.ForeignKey(
        InsuranceBranch,
        on_delete=models.PROTECT,
        related_name='policies',
        verbose_name='Ramo de Seguro'
    )
    source_proposal = models.ForeignKey(
        Proposal,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='generated_policies',
        verbose_name='Proposta de Origem'
    )
    policy_number = models.CharField(
        max_length=50,
        db_index=True,
        verbose_name='Número da Apólice'
    )
    status = models.CharField(
        max_length=20,
        choices=PolicyStatus.choices,
        default=PolicyStatus.ACTIVE,
        db_index=True,
        verbose_name='Status da Apólice'
    )
    start_date = models.DateField(
        verbose_name='Início de Vigência'
    )
    end_date = models.DateField(
        verbose_name='Fim de Vigência'
    )
    premium_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name='Prêmio Total (R$)'
    )
    commission_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name='Comissão da Corretora (R$)'
    )
    notes = models.TextField(
        blank=True,
        verbose_name='Observações da Apólice'
    )

    class Meta(TenantModel.Meta):
        verbose_name = 'Apólice'
        verbose_name_plural = 'Apólices'
        ordering = ['-start_date', '-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['tenant', 'policy_number'],
                name='unique_tenant_policy_number'
            )
        ]
        indexes = [
            models.Index(fields=['tenant', 'policy_number']),
            models.Index(fields=['tenant', 'status']),
            models.Index(fields=['tenant', 'client']),
            models.Index(fields=['tenant', 'insurer']),
            models.Index(fields=['tenant', 'branch']),
            models.Index(fields=['tenant', 'start_date', 'end_date']),
            models.Index(fields=['tenant', 'created_at']),
        ]

    def __str__(self):
        return f'Apólice #{self.policy_number} — {self.client.name} ({self.insurer.name})'

    @property
    def is_currently_effective(self):
        today = timezone.now().date()
        return self.status == PolicyStatus.ACTIVE and self.start_date <= today <= self.end_date


class ItemType(models.TextChoices):
    '''
    Types of coverable insurable objects (PRD Section 19.8).
    '''
    VEHICLE = 'VEHICLE', 'Veículo / Frota'
    PROPERTY = 'PROPERTY', 'Imóvel / Residência / Edificação'
    PERSON = 'PERSON', 'Pessoa / Vida / Saúde'
    CARGO = 'CARGO', 'Carga / Transporte'
    EQUIPMENT = 'EQUIPMENT', 'Maquinário / Equipamento'
    OTHER = 'OTHER', 'Outro Bem Segurável'


class CoveredItem(TenantModel):
    '''
    Insurable object (veículo, imóvel, vida, etc.) covered under a Proposal or Policy.
    Scoped to Tenant.
    '''

    proposal = models.ForeignKey(
        Proposal,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name='covered_items',
        verbose_name='Proposta Vinculada'
    )
    policy = models.ForeignKey(
        Policy,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name='covered_items',
        verbose_name='Apólice Vinculada'
    )
    item_type = models.CharField(
        max_length=30,
        choices=ItemType.choices,
        default=ItemType.VEHICLE,
        db_index=True,
        verbose_name='Tipo de Objeto'
    )
    description = models.CharField(
        max_length=255,
        verbose_name='Descrição do Objeto Segurado'
    )
    external_reference = models.CharField(
        max_length=100,
        blank=True,
        db_index=True,
        verbose_name='Identificador Externo / Placa / Chassi / Matrícula'
    )
    metadata = models.JSONField(
        default=dict,
        blank=True,
        verbose_name='Metadados Técnicos'
    )

    class Meta(TenantModel.Meta):
        verbose_name = 'Item Coberto'
        verbose_name_plural = 'Itens Cobertos'
        ordering = ['description']
        indexes = [
            models.Index(fields=['tenant', 'proposal']),
            models.Index(fields=['tenant', 'policy']),
            models.Index(fields=['tenant', 'item_type']),
            models.Index(fields=['tenant', 'created_at']),
        ]

    def __str__(self):
        ref = f' [{self.external_reference}]' if self.external_reference else ''
        return f'{self.description}{ref}'


class Coverage(TenantModel):
    '''
    Coverage line associated with a specific CoveredItem (RF-09, PRD Section 19.9).
    Scoped to Tenant.
    '''

    covered_item = models.ForeignKey(
        CoveredItem,
        on_delete=models.CASCADE,
        related_name='coverages',
        verbose_name='Item Coberto'
    )
    name = models.CharField(
        max_length=150,
        db_index=True,
        verbose_name='Nome da Cobertura'
    )
    description = models.TextField(
        blank=True,
        verbose_name='Descrição / Condições da Cobertura'
    )
    limit_amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name='Limite Máximo de Indenização (LMI) (R$)'
    )
    deductible_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name='Franquia (R$)'
    )
    premium_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name='Prêmio Específico (R$)'
    )
    is_active = models.BooleanField(
        default=True,
        verbose_name='Ativa'
    )

    class Meta(TenantModel.Meta):
        verbose_name = 'Cobertura'
        verbose_name_plural = 'Coberturas'
        ordering = ['name']
        indexes = [
            models.Index(fields=['tenant', 'covered_item']),
            models.Index(fields=['tenant', 'name']),
            models.Index(fields=['tenant', 'is_active']),
            models.Index(fields=['tenant', 'created_at']),
        ]

    def __str__(self):
        return f'{self.name} (LMI: R$ {self.limit_amount})'


class ProposalConversionLog(TenantModel):
    '''
    Audits and records each proposal-to-policy conversion attempt.
    Guarantees idempotency and history tracking (Sprint 4).
    Scoped to Tenant.
    '''

    proposal = models.ForeignKey(
        Proposal,
        on_delete=models.CASCADE,
        related_name='conversion_logs',
        verbose_name='Proposta'
    )
    policy = models.ForeignKey(
        Policy,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='conversion_logs',
        verbose_name='Apólice Gerada'
    )
    performed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='proposal_conversions',
        verbose_name='Operador'
    )
    status_before = models.CharField(
        max_length=30,
        verbose_name='Status Anterior'
    )
    status_after = models.CharField(
        max_length=30,
        verbose_name='Status Posterior'
    )
    idempotency_key = models.CharField(
        max_length=100,
        blank=True,
        db_index=True,
        verbose_name='Chave de Idempotência'
    )
    details = models.JSONField(
        default=dict,
        blank=True,
        verbose_name='Detalhes da Conversão'
    )

    class Meta(TenantModel.Meta):
        verbose_name = 'Histórico de Conversão'
        verbose_name_plural = 'Histórico de Conversões'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['tenant', 'proposal']),
            models.Index(fields=['tenant', 'idempotency_key']),
            models.Index(fields=['tenant', 'created_at']),
        ]

    def __str__(self):
        return f'Conversão Proposta #{self.proposal.number} -> Apólice #{self.policy.policy_number if self.policy else "N/A"}'


class EndorsementType(models.TextChoices):
    '''
    Endorsement types for insurance policies (PRD Section 19.11).
    '''
    MODIFICATION = 'MODIFICATION', 'Alteração Cadastral / Cláusulas'
    INCLUSION = 'INCLUSION', 'Inclusão de Item ou Cobertura'
    EXCLUSION = 'EXCLUSION', 'Exclusão de Item ou Cobertura'
    CANCELLATION = 'CANCELLATION', 'Cancelamento / Rescisão'
    ADDRESS_CHANGE = 'ADDRESS_CHANGE', 'Alteração de Endereço / Local de Risco'
    TRANSFER = 'TRANSFER', 'Transferência de Titularidade'
    OTHER = 'OTHER', 'Outros Endossos'


class EndorsementStatus(models.TextChoices):
    '''
    Lifecycle statuses for an endorsement.
    '''
    DRAFT = 'DRAFT', 'Rascunho'
    REQUESTED = 'REQUESTED', 'Solicitado à Seguradora'
    ISSUED = 'ISSUED', 'Emitido / Em Vigor'
    CANCELLED = 'CANCELLED', 'Cancelado'


class Endorsement(TenantModel):
    '''
    Policy endorsement (Endosso de apólice) representing contractual changes,
    additions, exclusions, cancellations, and premium delta (PRD Section 19.11).
    Scoped to Tenant.
    '''

    policy = models.ForeignKey(
        Policy,
        on_delete=models.PROTECT,
        related_name='endorsements',
        verbose_name='Apólice'
    )
    number = models.CharField(
        max_length=50,
        db_index=True,
        verbose_name='Número do Endosso'
    )
    endorsement_type = models.CharField(
        max_length=30,
        choices=EndorsementType.choices,
        default=EndorsementType.MODIFICATION,
        verbose_name='Tipo de Endosso'
    )
    status = models.CharField(
        max_length=20,
        choices=EndorsementStatus.choices,
        default=EndorsementStatus.DRAFT,
        db_index=True,
        verbose_name='Status do Endosso'
    )
    effective_date = models.DateField(
        verbose_name='Início de Vigência do Endosso'
    )
    description = models.TextField(
        verbose_name='Descrição da Alteração'
    )
    premium_delta = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name='Diferencial de Prêmio (+/- R$)',
        help_text='Valor a cobrar (positivo) ou a restituir (negativo) ao segurado'
    )

    class Meta(TenantModel.Meta):
        verbose_name = 'Endosso'
        verbose_name_plural = 'Endossos'
        ordering = ['-effective_date', '-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['tenant', 'policy', 'number'],
                name='unique_tenant_policy_endorsement_number'
            )
        ]
        indexes = [
            models.Index(fields=['tenant', 'policy']),
            models.Index(fields=['tenant', 'number']),
            models.Index(fields=['tenant', 'status']),
            models.Index(fields=['tenant', 'effective_date']),
            models.Index(fields=['tenant', 'created_at']),
        ]

    def __str__(self):
        return f'Endosso #{self.number} — Apólice #{self.policy.policy_number}'

    @property
    def type(self):
        return self.endorsement_type

    def clean(self):
        super().clean()
        if self.tenant_id and self.policy_id:
            if self.policy.tenant_id != self.tenant_id:
                raise ValidationError({'policy': 'A apólice informada pertence a outro tenant.'})

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)


class RenewalStatus(models.TextChoices):
    '''
    Lifecycle statuses for policy renewal management (PRD Section 19.12).
    '''
    PENDING = 'PENDING', 'Pendente / A Iniciar'
    IN_NEGOTIATION = 'IN_NEGOTIATION', 'Em Negociação'
    PROPOSAL_SENT = 'PROPOSAL_SENT', 'Proposta Enviada'
    RENEWED = 'RENEWED', 'Renovada com Sucesso'
    NOT_RENEWED = 'NOT_RENEWED', 'Não Renovada / Recusada'
    LOST_COMPETITION = 'LOST_COMPETITION', 'Perdida para Concorrência'
    CANCELLED = 'CANCELLED', 'Cancelada'


class Renewal(TenantModel):
    '''
    Policy renewal tracking (Renovação de Apólice).
    Manages deadlines, producer assignment, status, and linked renewed policy (PRD Section 19.12).
    Scoped to Tenant.
    '''

    policy = models.ForeignKey(
        Policy,
        on_delete=models.CASCADE,
        related_name='renewals',
        verbose_name='Apólice a Renovar'
    )
    target_date = models.DateField(
        db_index=True,
        verbose_name='Data Alvo de Renovação',
        help_text='Geralmente coincidente ou anterior à data final de vigência da apólice'
    )
    status = models.CharField(
        max_length=20,
        choices=RenewalStatus.choices,
        default=RenewalStatus.PENDING,
        db_index=True,
        verbose_name='Status da Renovação'
    )
    owner_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='assigned_renewals',
        verbose_name='Responsável / Produtor'
    )
    notes = models.TextField(
        blank=True,
        verbose_name='Observações / Histórico da Renovação'
    )
    renewed_policy = models.ForeignKey(
        Policy,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='renewed_from_renewals',
        verbose_name='Nova Apólice Gerada'
    )

    class Meta(TenantModel.Meta):
        verbose_name = 'Renovação'
        verbose_name_plural = 'Renovações'
        ordering = ['target_date', '-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['tenant', 'policy'],
                name='unique_tenant_policy_renewal'
            )
        ]
        indexes = [
            models.Index(fields=['tenant', 'policy']),
            models.Index(fields=['tenant', 'target_date']),
            models.Index(fields=['tenant', 'status']),
            models.Index(fields=['tenant', 'owner_user']),
            models.Index(fields=['tenant', 'created_at']),
        ]

    def __str__(self):
        return f'Renovação: Apólice #{self.policy.policy_number} (Alvo: {self.target_date})'

    def clean(self):
        super().clean()
        if self.tenant_id and self.policy_id:
            if self.policy.tenant_id != self.tenant_id:
                raise ValidationError({'policy': 'A apólice informada pertence a outro tenant.'})
        if self.tenant_id and self.renewed_policy_id:
            if self.renewed_policy.tenant_id != self.tenant_id:
                raise ValidationError({'renewed_policy': 'A nova apólice gerada informada pertence a outro tenant.'})

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

