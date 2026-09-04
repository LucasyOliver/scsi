'''
Commissions domain models for SCSI.
Implements Agent, Producer, CommissionRule, Commission, and CommissionSettlement (PRD Sections 19.17 - 19.21).
Enforces tenant scoping, hierarchy, calculation traceability, and settlement approvals.
'''

from decimal import Decimal
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from base.models import TenantModel


class PersonType(models.TextChoices):
    '''
    Legal person types (Pessoa Física ou Jurídica).
    '''
    INDIVIDUAL = 'INDIVIDUAL', 'Pessoa Física (CPF)'
    COMPANY = 'COMPANY', 'Pessoa Jurídica (CNPJ)'


class CommissionBaseType(models.TextChoices):
    '''
    Base for calculating commission or repasse.
    '''
    PREMIUM = 'PREMIUM', 'Prêmio da Apólice'
    COMMISSION = 'COMMISSION', 'Comissão da Corretora (Repasse)'


class CommissionStatus(models.TextChoices):
    '''
    Lifecycle statuses for brokerage commissions.
    '''
    PENDING = 'PENDING', 'Pendente'
    CONFIRMED = 'CONFIRMED', 'Confirmada'
    RECEIVED = 'RECEIVED', 'Recebida da Seguradora'
    CANCELLED = 'CANCELLED', 'Cancelada'


class SettlementStatus(models.TextChoices):
    '''
    Lifecycle statuses for commission settlements (repasses).
    '''
    PENDING = 'PENDING', 'Pendente de Aprovação'
    APPROVED = 'APPROVED', 'Aprovado'
    PAID = 'PAID', 'Pago / Liquidado'
    CANCELLED = 'CANCELLED', 'Cancelado'


# ==============================================================================
# Commercial Hierarchy: Agent & Producer (PRD Sections 19.17, 19.18)
# ==============================================================================

class Agent(TenantModel):
    '''
    Commercial intermediary or partner network supervisor (Agente Parceiro).
    Scoped to Tenant (PRD Section 19.17).
    '''

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='agent_profiles',
        verbose_name='Usuário de Acesso Vinculado',
        help_text='Usuário do sistema vinculado a este agente parceiro'
    )
    person_type = models.CharField(
        max_length=20,
        choices=PersonType.choices,
        default=PersonType.INDIVIDUAL,
        verbose_name='Tipo de Pessoa'
    )
    name = models.CharField(
        max_length=255,
        db_index=True,
        verbose_name='Nome Completo / Razão Social'
    )
    tax_id = models.CharField(
        max_length=20,
        db_index=True,
        verbose_name='CPF / CNPJ'
    )
    email = models.EmailField(
        blank=True,
        verbose_name='E-mail de Contato'
    )
    phone = models.CharField(
        max_length=30,
        blank=True,
        verbose_name='Telefone / WhatsApp'
    )
    is_active = models.BooleanField(
        default=True,
        db_index=True,
        verbose_name='Ativo'
    )

    class Meta(TenantModel.Meta):
        verbose_name = 'Agente'
        verbose_name_plural = 'Agentes'
        ordering = ['name']
        constraints = [
            models.UniqueConstraint(
                fields=['tenant', 'tax_id'],
                name='unique_tenant_agent_tax_id'
            )
        ]

    def __str__(self):
        return f'{self.name} ({self.get_person_type_display()})'


class Producer(TenantModel):
    '''
    Insurance producer / sales broker (Produtor Comercial).
    Scoped to Tenant (PRD Section 19.18).
    May optionally be linked to an supervising Agent.
    '''

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='producer_profiles',
        verbose_name='Usuário de Acesso Vinculado',
        help_text='Usuário do sistema vinculado a este produtor'
    )
    agent = models.ForeignKey(
        Agent,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='producers',
        verbose_name='Agente Supervisor',
        help_text='Agente comercial ao qual o produtor está subordinado (opcional)'
    )
    name = models.CharField(
        max_length=255,
        db_index=True,
        verbose_name='Nome do Produtor'
    )
    tax_id = models.CharField(
        max_length=20,
        db_index=True,
        verbose_name='CPF / CNPJ'
    )
    email = models.EmailField(
        blank=True,
        verbose_name='E-mail'
    )
    phone = models.CharField(
        max_length=30,
        blank=True,
        verbose_name='Telefone / Celular'
    )
    is_active = models.BooleanField(
        default=True,
        db_index=True,
        verbose_name='Ativo'
    )

    class Meta(TenantModel.Meta):
        verbose_name = 'Produtor'
        verbose_name_plural = 'Produtores'
        ordering = ['name']
        constraints = [
            models.UniqueConstraint(
                fields=['tenant', 'tax_id'],
                name='unique_tenant_producer_tax_id'
            )
        ]

    def __str__(self):
        if self.agent:
            return f'{self.name} (Agente: {self.agent.name})'
        return self.name

    def clean(self):
        super().clean()
        if self.agent and self.tenant_id and self.agent.tenant_id != self.tenant_id:
            raise ValidationError({'agent': 'O agente supervisor deve pertencer à mesma corretora (tenant).'})


# ==============================================================================
# Commission Rules (PRD Section 19.19)
# ==============================================================================

class CommissionRule(TenantModel):
    '''
    Configurable commission and repasse calculation rules.
    Scoped to Tenant (PRD Section 19.19).
    Matches policies by insurer, branch, producer, and/or agent.
    '''

    name = models.CharField(
        max_length=255,
        verbose_name='Nome da Regra'
    )
    branch = models.ForeignKey(
        'insurance.InsuranceBranch',
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name='commission_rules',
        verbose_name='Ramo de Seguro (Opcional)',
        help_text='Deixe em branco para aplicar a todos os ramos'
    )
    insurer = models.ForeignKey(
        'insurers.Insurer',
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name='commission_rules',
        verbose_name='Seguradora (Opcional)',
        help_text='Deixe em branco para aplicar a todas as seguradoras'
    )
    producer = models.ForeignKey(
        Producer,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name='commission_rules',
        verbose_name='Produtor (Opcional)',
        help_text='Se informado, regra de repasse específica para este produtor'
    )
    agent = models.ForeignKey(
        Agent,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name='commission_rules',
        verbose_name='Agente (Opcional)',
        help_text='Se informado, regra de repasse específica para este agente'
    )
    base_type = models.CharField(
        max_length=20,
        choices=CommissionBaseType.choices,
        default=CommissionBaseType.PREMIUM,
        verbose_name='Base de Cálculo'
    )
    percentage = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        verbose_name='Percentual (%)',
        help_text='Ex: 15.00 para 15%'
    )
    valid_from = models.DateField(
        null=True,
        blank=True,
        verbose_name='Vigência Inicial'
    )
    valid_until = models.DateField(
        null=True,
        blank=True,
        verbose_name='Vigência Final'
    )
    priority = models.IntegerField(
        default=0,
        verbose_name='Prioridade',
        help_text='Regras com maior prioridade têm precedência sobre regras gerais'
    )
    is_active = models.BooleanField(
        default=True,
        db_index=True,
        verbose_name='Ativo'
    )

    class Meta(TenantModel.Meta):
        verbose_name = 'Regra de Comissão'
        verbose_name_plural = 'Regras de Comissão'
        ordering = ['-priority', '-created_at']

    def __str__(self):
        target = 'Geral'
        if self.producer:
            target = f'Produtor: {self.producer.name}'
        elif self.agent:
            target = f'Agente: {self.agent.name}'
        return f'{self.name} — {self.percentage}% ({target})'

    def clean(self):
        super().clean()
        if self.percentage is not None and (self.percentage < Decimal('0.00') or self.percentage > Decimal('100.00')):
            raise ValidationError({'percentage': 'O percentual de comissão deve estar entre 0.00% e 100.00%.'})

        if self.branch and self.tenant_id and self.branch.tenant_id != self.tenant_id:
            raise ValidationError({'branch': 'O ramo selecionado deve pertencer à mesma corretora.'})

        if self.insurer and self.tenant_id and self.insurer.tenant_id != self.tenant_id:
            raise ValidationError({'insurer': 'A seguradora selecionada deve pertencer à mesma corretora.'})

        if self.producer and self.tenant_id and self.producer.tenant_id != self.tenant_id:
            raise ValidationError({'producer': 'O produtor selecionado deve pertencer à mesma corretora.'})

        if self.agent and self.tenant_id and self.agent.tenant_id != self.tenant_id:
            raise ValidationError({'agent': 'O agente selecionado deve pertencer à mesma corretora.'})


# ==============================================================================
# Commission & Settlements (PRD Sections 19.20, 19.21)
# ==============================================================================

class Commission(TenantModel):
    '''
    Commission earned by the brokerage on a specific Policy (Comissão da Corretora).
    Scoped to Tenant (PRD Section 19.20).
    Originates settlements (repasses) for producers and agents.
    '''

    policy = models.ForeignKey(
        'insurance.Policy',
        on_delete=models.CASCADE,
        related_name='commissions',
        verbose_name='Apólice de Seguro'
    )
    producer = models.ForeignKey(
        Producer,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='commissions',
        verbose_name='Produtor Responsável'
    )
    agent = models.ForeignKey(
        Agent,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='commissions',
        verbose_name='Agente Supervisor'
    )
    source_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name='Base de Cálculo (Prêmio R$)'
    )
    percentage = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name='Percentual da Corretora (%)'
    )
    commission_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name='Valor da Comissão (R$)'
    )
    status = models.CharField(
        max_length=20,
        choices=CommissionStatus.choices,
        default=CommissionStatus.PENDING,
        db_index=True,
        verbose_name='Status da Comissão'
    )
    calculated_at = models.DateTimeField(
        default=timezone.now,
        db_index=True,
        verbose_name='Data do Cálculo'
    )
    rule_reference = models.CharField(
        max_length=255,
        blank=True,
        verbose_name='Referência da Regra'
    )
    notes = models.TextField(
        blank=True,
        verbose_name='Observações'
    )

    class Meta(TenantModel.Meta):
        verbose_name = 'Comissão da Corretora'
        verbose_name_plural = 'Comissões da Corretora'
        ordering = ['-calculated_at', '-id']
        indexes = [
            models.Index(fields=['tenant', 'status']),
            models.Index(fields=['tenant', 'policy']),
            models.Index(fields=['tenant', 'calculated_at']),
        ]

    def __str__(self):
        return f'Comissão Apólice #{self.policy.policy_number} — R$ {self.commission_amount}'

    def clean(self):
        super().clean()
        if self.policy and self.tenant_id and self.policy.tenant_id != self.tenant_id:
            raise ValidationError({'policy': 'A apólice deve pertencer à mesma corretora.'})


class CommissionSettlement(TenantModel):
    '''
    Commission repasse / payout to an Agent or Producer (Repasse de Comissão).
    Scoped to Tenant (PRD Section 19.21).
    Requires managerial approval before being marked as paid.
    '''

    commission = models.ForeignKey(
        Commission,
        on_delete=models.CASCADE,
        related_name='settlements',
        verbose_name='Comissão de Origem'
    )
    agent = models.ForeignKey(
        Agent,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='settlements',
        verbose_name='Agente Favorecido'
    )
    producer = models.ForeignKey(
        Producer,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='settlements',
        verbose_name='Produtor Favorecido'
    )
    basis_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name='Base do Repasse (R$)'
    )
    percentage = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name='Percentual do Repasse (%)'
    )
    settlement_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name='Valor do Repasse (R$)'
    )
    status = models.CharField(
        max_length=20,
        choices=SettlementStatus.choices,
        default=SettlementStatus.PENDING,
        db_index=True,
        verbose_name='Status do Repasse'
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='approved_settlements',
        verbose_name='Aprovado por'
    )
    approved_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name='Data de Aprovação'
    )
    paid_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name='Data do Pagamento'
    )
    notes = models.TextField(
        blank=True,
        verbose_name='Observações do Repasse'
    )

    class Meta(TenantModel.Meta):
        verbose_name = 'Repasse de Comissão'
        verbose_name_plural = 'Repasses de Comissão'
        ordering = ['-created_at', '-id']
        indexes = [
            models.Index(fields=['tenant', 'status']),
            models.Index(fields=['tenant', 'producer']),
            models.Index(fields=['tenant', 'agent']),
        ]

    def __str__(self):
        recipient = self.producer.name if self.producer else (self.agent.name if self.agent else 'N/A')
        return f'Repasse #{self.pk} — {recipient} — R$ {self.settlement_amount}'

    def clean(self):
        super().clean()
        if not self.agent and not self.producer:
            raise ValidationError('O repasse deve ser destinado a um Produtor ou a um Agente.')

        if self.commission and self.tenant_id and self.commission.tenant_id != self.tenant_id:
            raise ValidationError({'commission': 'A comissão de origem pertence a outra corretora.'})

        if self.agent and self.tenant_id and self.agent.tenant_id != self.tenant_id:
            raise ValidationError({'agent': 'O agente pertence a outra corretora.'})

        if self.producer and self.tenant_id and self.producer.tenant_id != self.tenant_id:
            raise ValidationError({'producer': 'O produtor pertence a outra corretora.'})
