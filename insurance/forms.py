'''
Forms for Insurance domain entities (Branches, Proposals, Policies, CoveredItems, Coverages).
Styled with ConcreteOS design system tokens.
'''

import uuid
from django import forms
from accounts.models import CustomUser
from clients.models import Client
from insurance.models import (
    Coverage,
    CoveredItem,
    Endorsement,
    EndorsementStatus,
    EndorsementType,
    InsuranceBranch,
    ItemType,
    Policy,
    PolicyStatus,
    Proposal,
    ProposalStatus,
    Renewal,
    RenewalStatus,
)
from insurers.models import Insurer

INPUT_CSS = (
    'w-full px-3.5 py-2.5 bg-white border border-black/10 rounded-[10px] '
    'text-sm text-[#0E0E0E] placeholder:text-[#6B7280] '
    'focus:outline-none focus:ring-2 focus:ring-[#166534] focus:border-transparent '
    'transition-all duration-150'
)

SELECT_CSS = (
    'w-full px-3.5 py-2.5 bg-white border border-black/10 rounded-[10px] '
    'text-sm text-[#0E0E0E] '
    'focus:outline-none focus:ring-2 focus:ring-[#166534] focus:border-transparent '
    'transition-all duration-150'
)

TEXTAREA_CSS = (
    'w-full px-3.5 py-2.5 bg-white border border-black/10 rounded-[10px] '
    'text-sm text-[#0E0E0E] placeholder:text-[#6B7280] '
    'focus:outline-none focus:ring-2 focus:ring-[#166534] focus:border-transparent '
    'transition-all duration-150'
)


class InsuranceBranchForm(forms.ModelForm):
    '''
    Form to create or update InsuranceBranch records scoped to Tenant.
    '''

    class Meta:
        model = InsuranceBranch
        fields = ['name', 'code', 'description', 'is_active']
        widgets = {
            'name': forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': 'Ex: Automóvel, Vida Individual, Residencial'}),
            'code': forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': 'Ex: 0531, 0118'}),
            'description': forms.Textarea(attrs={'class': TEXTAREA_CSS, 'rows': 3, 'placeholder': 'Definições do ramo e escopo das coberturas...'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'h-4 w-4 rounded border-black/20 text-[#166534] focus:ring-[#166534]'}),
        }

    def __init__(self, tenant=None, *args, **kwargs):
        self.tenant = tenant
        super().__init__(*args, **kwargs)

    def clean_name(self):
        name = self.cleaned_data['name'].strip()
        if self.tenant:
            qs = InsuranceBranch.objects.filter(tenant=self.tenant, name__iexact=name)
            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise forms.ValidationError('Já existe um ramo com este nome cadastrado nesta corretora.')
        return name

    def clean_code(self):
        code = self.cleaned_data.get('code', '').strip()
        if code and self.tenant:
            qs = InsuranceBranch.objects.filter(tenant=self.tenant, code__iexact=code)
            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise forms.ValidationError('Já existe um ramo com este código cadastrado nesta corretora.')
        return code


class ProposalForm(forms.ModelForm):
    '''
    Form for commercial Proposal creation and edition.
    Strictly filters foreign keys to active tenant.
    '''

    class Meta:
        model = Proposal
        fields = [
            'number', 'client', 'insurer', 'branch', 'status',
            'issued_at', 'valid_until', 'premium_amount', 'insured_amount', 'notes'
        ]
        widgets = {
            'number': forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': 'Ex: PROP-2026-001'}),
            'client': forms.Select(attrs={'class': SELECT_CSS}),
            'insurer': forms.Select(attrs={'class': SELECT_CSS}),
            'branch': forms.Select(attrs={'class': SELECT_CSS}),
            'status': forms.Select(attrs={'class': SELECT_CSS}),
            'issued_at': forms.DateInput(attrs={'class': INPUT_CSS, 'type': 'date'}),
            'valid_until': forms.DateInput(attrs={'class': INPUT_CSS, 'type': 'date'}),
            'premium_amount': forms.NumberInput(attrs={'class': INPUT_CSS, 'step': '0.01', 'placeholder': '0.00'}),
            'insured_amount': forms.NumberInput(attrs={'class': INPUT_CSS, 'step': '0.01', 'placeholder': '0.00'}),
            'notes': forms.Textarea(attrs={'class': TEXTAREA_CSS, 'rows': 3, 'placeholder': 'Detalhes da cotação, comissões acordadas, condições comerciais...'}),
        }

    def __init__(self, tenant=None, *args, **kwargs):
        self.tenant = tenant
        super().__init__(*args, **kwargs)
        if tenant:
            self.fields['client'].queryset = Client.objects.filter(tenant=tenant, is_active=True).order_by('name')
            self.fields['insurer'].queryset = Insurer.objects.filter(tenant=tenant, is_active=True).order_by('name')
            self.fields['branch'].queryset = InsuranceBranch.objects.filter(tenant=tenant, is_active=True).order_by('name')

    def clean_number(self):
        number = self.cleaned_data['number'].strip()
        if self.tenant:
            qs = Proposal.objects.filter(tenant=self.tenant, number__iexact=number)
            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise forms.ValidationError('Já existe uma proposta cadastrada com este número nesta corretora.')
        return number


class ProposalConvertForm(forms.Form):
    '''
    Form to trigger "Gerar apólice" from a proposal (RF-10, UC-02).
    Includes unique idempotency key.
    '''

    policy_number = forms.CharField(
        label='Número da Nova Apólice (opcional)',
        required=False,
        widget=forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': 'Deixe em branco para gerar automaticamente'})
    )
    start_date = forms.DateField(
        label='Início da Vigência',
        widget=forms.DateInput(attrs={'class': INPUT_CSS, 'type': 'date'})
    )
    end_date = forms.DateField(
        label='Fim da Vigência',
        widget=forms.DateInput(attrs={'class': INPUT_CSS, 'type': 'date'})
    )
    commission_amount = forms.DecimalField(
        label='Comissão da Corretora (R$)',
        required=False,
        max_digits=12,
        decimal_places=2,
        widget=forms.NumberInput(attrs={'class': INPUT_CSS, 'step': '0.01', 'placeholder': 'Deixe em branco para calcular 15%'})
    )
    idempotency_key = forms.CharField(
        widget=forms.HiddenInput(),
        initial=lambda: str(uuid.uuid4())
    )


class PolicyForm(forms.ModelForm):
    '''
    Form for direct Policy creation or update.
    '''

    class Meta:
        model = Policy
        fields = [
            'policy_number', 'client', 'insurer', 'branch', 'status',
            'start_date', 'end_date', 'premium_amount', 'commission_amount', 'notes'
        ]
        widgets = {
            'policy_number': forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': 'Ex: APO-2026-0089'}),
            'client': forms.Select(attrs={'class': SELECT_CSS}),
            'insurer': forms.Select(attrs={'class': SELECT_CSS}),
            'branch': forms.Select(attrs={'class': SELECT_CSS}),
            'status': forms.Select(attrs={'class': SELECT_CSS}),
            'start_date': forms.DateInput(attrs={'class': INPUT_CSS, 'type': 'date'}),
            'end_date': forms.DateInput(attrs={'class': INPUT_CSS, 'type': 'date'}),
            'premium_amount': forms.NumberInput(attrs={'class': INPUT_CSS, 'step': '0.01', 'placeholder': '0.00'}),
            'commission_amount': forms.NumberInput(attrs={'class': INPUT_CSS, 'step': '0.01', 'placeholder': '0.00'}),
            'notes': forms.Textarea(attrs={'class': TEXTAREA_CSS, 'rows': 3, 'placeholder': 'Observações contratuais e cláusulas especiais...'}),
        }

    def __init__(self, tenant=None, *args, **kwargs):
        self.tenant = tenant
        super().__init__(*args, **kwargs)
        if tenant:
            self.fields['client'].queryset = Client.objects.filter(tenant=tenant, is_active=True).order_by('name')
            self.fields['insurer'].queryset = Insurer.objects.filter(tenant=tenant, is_active=True).order_by('name')
            self.fields['branch'].queryset = InsuranceBranch.objects.filter(tenant=tenant, is_active=True).order_by('name')

    def clean_policy_number(self):
        policy_number = self.cleaned_data['policy_number'].strip()
        if self.tenant:
            qs = Policy.objects.filter(tenant=self.tenant, policy_number__iexact=policy_number)
            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise forms.ValidationError('Já existe uma apólice cadastrada com este número nesta corretora.')
        return policy_number


class CoveredItemForm(forms.ModelForm):
    '''
    Form to add an insurable object (veículo, imóvel, etc.) to a Proposal or Policy.
    '''

    class Meta:
        model = CoveredItem
        fields = ['item_type', 'description', 'external_reference']
        widgets = {
            'item_type': forms.Select(attrs={'class': SELECT_CSS}),
            'description': forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': 'Ex: Honda Civic Touring 1.5 Turbo 2024'}),
            'external_reference': forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': 'Placa, Chassi, Matrícula do Imóvel...'}),
        }


class CoverageForm(forms.ModelForm):
    '''
    Form to add or edit a specific coverage under a CoveredItem.
    '''

    class Meta:
        model = Coverage
        fields = ['name', 'description', 'limit_amount', 'deductible_amount', 'premium_amount', 'is_active']
        widgets = {
            'name': forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': 'Ex: Casco 100% Tabela FIPE, RCF-V Danos Materiais...'}),
            'description': forms.Textarea(attrs={'class': TEXTAREA_CSS, 'rows': 2, 'placeholder': 'Condições particulares, franquia reduzida, etc.'}),
            'limit_amount': forms.NumberInput(attrs={'class': INPUT_CSS, 'step': '0.01', 'placeholder': '0.00'}),
            'deductible_amount': forms.NumberInput(attrs={'class': INPUT_CSS, 'step': '0.01', 'placeholder': '0.00'}),
            'premium_amount': forms.NumberInput(attrs={'class': INPUT_CSS, 'step': '0.01', 'placeholder': '0.00'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'h-4 w-4 rounded border-black/20 text-[#166534] focus:ring-[#166534]'}),
        }


class EndorsementForm(forms.ModelForm):
    '''
    Form to record an endorsement on an active policy (Sprint 5).
    '''

    class Meta:
        model = Endorsement
        fields = ['policy', 'number', 'endorsement_type', 'status', 'effective_date', 'premium_delta', 'description']
        widgets = {
            'policy': forms.Select(attrs={'class': SELECT_CSS}),
            'number': forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': 'Ex: 001/2026'}),
            'endorsement_type': forms.Select(attrs={'class': SELECT_CSS}),
            'status': forms.Select(attrs={'class': SELECT_CSS}),
            'effective_date': forms.DateInput(attrs={'class': INPUT_CSS, 'type': 'date'}),
            'premium_delta': forms.NumberInput(attrs={'class': INPUT_CSS, 'step': '0.01', 'placeholder': '0.00'}),
            'description': forms.Textarea(attrs={'class': TEXTAREA_CSS, 'rows': 3, 'placeholder': 'Descreva detalhadamente a alteração efetuada na apólice...'}),
        }

    def __init__(self, tenant=None, policy_id=None, *args, **kwargs):
        self.tenant = tenant
        super().__init__(*args, **kwargs)
        if tenant:
            self.fields['policy'].queryset = Policy.objects.filter(tenant=tenant)
        if policy_id:
            self.fields['policy'].initial = policy_id


class RenewalForm(forms.ModelForm):
    '''
    Form to schedule, monitor, and record policy renewals (Sprint 5).
    '''

    class Meta:
        model = Renewal
        fields = ['policy', 'target_date', 'status', 'owner_user', 'renewed_policy', 'notes']
        widgets = {
            'policy': forms.Select(attrs={'class': SELECT_CSS}),
            'target_date': forms.DateInput(attrs={'class': INPUT_CSS, 'type': 'date'}),
            'status': forms.Select(attrs={'class': SELECT_CSS}),
            'owner_user': forms.Select(attrs={'class': SELECT_CSS}),
            'renewed_policy': forms.Select(attrs={'class': SELECT_CSS}),
            'notes': forms.Textarea(attrs={'class': TEXTAREA_CSS, 'rows': 3, 'placeholder': 'Condições de negociação, preferências do segurado, histórico...'}),
        }

    def __init__(self, tenant=None, policy_id=None, *args, **kwargs):
        self.tenant = tenant
        super().__init__(*args, **kwargs)
        if tenant:
            self.fields['policy'].queryset = Policy.objects.filter(tenant=tenant)
            self.fields['renewed_policy'].queryset = Policy.objects.filter(tenant=tenant)
            self.fields['owner_user'].queryset = CustomUser.objects.filter(
                tenant_memberships__tenant=tenant,
                tenant_memberships__is_active=True
            ).distinct()
        if policy_id:
            self.fields['policy'].initial = policy_id

