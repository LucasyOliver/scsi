'''
Forms for Commissions domain entities (Agent, Producer, CommissionRule, Commission, and Settlements).
Styled with ConcreteOS design system tokens.
'''

from django import forms
from accounts.models import CustomUser
from commissions.models import (
    Agent,
    Commission,
    CommissionBaseType,
    CommissionRule,
    CommissionSettlement,
    Producer,
)
from insurance.models import InsuranceBranch, Policy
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

CHECKBOX_CSS = 'h-4 w-4 rounded border-black/20 text-[#166534] focus:ring-[#166534]'


class AgentForm(forms.ModelForm):
    '''
    Form to create or edit an Agent.
    '''

    class Meta:
        model = Agent
        fields = ['name', 'person_type', 'tax_id', 'email', 'phone', 'user', 'is_active']
        widgets = {
            'name': forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': 'Ex: Representações Comerciais Santos Ltda'}),
            'person_type': forms.Select(attrs={'class': SELECT_CSS}),
            'tax_id': forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': 'CPF ou CNPJ'}),
            'email': forms.EmailInput(attrs={'class': INPUT_CSS, 'placeholder': 'agente@parceiro.com.br'}),
            'phone': forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': '(11) 98765-4321'}),
            'user': forms.Select(attrs={'class': SELECT_CSS}),
            'is_active': forms.CheckboxInput(attrs={'class': CHECKBOX_CSS}),
        }

    def __init__(self, tenant=None, *args, **kwargs):
        self.tenant = tenant
        super().__init__(*args, **kwargs)
        if tenant:
            self.fields['user'].queryset = CustomUser.objects.filter(
                tenant_memberships__tenant=tenant,
                tenant_memberships__is_active=True
            ).distinct()


class ProducerForm(forms.ModelForm):
    '''
    Form to create or edit an insurance Producer.
    '''

    class Meta:
        model = Producer
        fields = ['name', 'agent', 'tax_id', 'email', 'phone', 'user', 'is_active']
        widgets = {
            'name': forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': 'Ex: Marcos Vinícius Oliveira'}),
            'agent': forms.Select(attrs={'class': SELECT_CSS}),
            'tax_id': forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': 'CPF ou CNPJ'}),
            'email': forms.EmailInput(attrs={'class': INPUT_CSS, 'placeholder': 'produtor@corretor.com.br'}),
            'phone': forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': '(11) 99888-7766'}),
            'user': forms.Select(attrs={'class': SELECT_CSS}),
            'is_active': forms.CheckboxInput(attrs={'class': CHECKBOX_CSS}),
        }

    def __init__(self, tenant=None, *args, **kwargs):
        self.tenant = tenant
        super().__init__(*args, **kwargs)
        if tenant:
            self.fields['agent'].queryset = Agent.objects.filter(tenant=tenant, is_active=True)
            self.fields['user'].queryset = CustomUser.objects.filter(
                tenant_memberships__tenant=tenant,
                tenant_memberships__is_active=True
            ).distinct()


class CommissionRuleForm(forms.ModelForm):
    '''
    Form to create or edit a CommissionRule.
    '''

    class Meta:
        model = CommissionRule
        fields = [
            'name',
            'insurer',
            'branch',
            'producer',
            'agent',
            'base_type',
            'percentage',
            'priority',
            'valid_from',
            'valid_until',
            'is_active',
        ]
        widgets = {
            'name': forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': 'Ex: Regra Auto Porto Seguro - Padrão 15%'}),
            'insurer': forms.Select(attrs={'class': SELECT_CSS}),
            'branch': forms.Select(attrs={'class': SELECT_CSS}),
            'producer': forms.Select(attrs={'class': SELECT_CSS}),
            'agent': forms.Select(attrs={'class': SELECT_CSS}),
            'base_type': forms.Select(attrs={'class': SELECT_CSS}),
            'percentage': forms.NumberInput(attrs={'class': INPUT_CSS, 'step': '0.01', 'placeholder': '15.00'}),
            'priority': forms.NumberInput(attrs={'class': INPUT_CSS, 'placeholder': '0'}),
            'valid_from': forms.DateInput(attrs={'class': INPUT_CSS, 'type': 'date'}),
            'valid_until': forms.DateInput(attrs={'class': INPUT_CSS, 'type': 'date'}),
            'is_active': forms.CheckboxInput(attrs={'class': CHECKBOX_CSS}),
        }

    def __init__(self, tenant=None, *args, **kwargs):
        self.tenant = tenant
        super().__init__(*args, **kwargs)
        if tenant:
            self.fields['insurer'].queryset = Insurer.objects.filter(tenant=tenant, is_active=True)
            self.fields['branch'].queryset = InsuranceBranch.objects.filter(tenant=tenant, is_active=True)
            self.fields['producer'].queryset = Producer.objects.filter(tenant=tenant, is_active=True)
            self.fields['agent'].queryset = Agent.objects.filter(tenant=tenant, is_active=True)


class CommissionCalculationForm(forms.Form):
    '''
    Form to trigger or recalculate commission for a policy with optional overrides.
    '''

    policy = forms.ModelChoiceField(
        queryset=Policy.objects.none(),
        widget=forms.Select(attrs={'class': SELECT_CSS}),
        label='Apólice de Seguro'
    )
    producer = forms.ModelChoiceField(
        queryset=Producer.objects.none(),
        required=False,
        widget=forms.Select(attrs={'class': SELECT_CSS}),
        label='Produtor Responsável (Opcional)'
    )
    agent = forms.ModelChoiceField(
        queryset=Agent.objects.none(),
        required=False,
        widget=forms.Select(attrs={'class': SELECT_CSS}),
        label='Agente Supervisor (Opcional)'
    )
    custom_percentage = forms.DecimalField(
        required=False,
        max_digits=5,
        decimal_places=2,
        widget=forms.NumberInput(attrs={'class': INPUT_CSS, 'step': '0.01', 'placeholder': 'Ex: 15.00 (deixe em branco para usar regra)'}),
        label='Percentual da Corretora (%) - Sobrescrever Regra'
    )
    overwrite = forms.BooleanField(
        required=False,
        initial=True,
        widget=forms.CheckboxInput(attrs={'class': CHECKBOX_CSS}),
        label='Sobrescrever cálculo anterior se já existir'
    )

    def __init__(self, tenant=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if tenant:
            self.fields['policy'].queryset = Policy.objects.filter(tenant=tenant)
            self.fields['producer'].queryset = Producer.objects.filter(tenant=tenant, is_active=True)
            self.fields['agent'].queryset = Agent.objects.filter(tenant=tenant, is_active=True)


class CommercialReportFilterForm(forms.Form):
    '''
    Filter form for commercial commission reports.
    '''

    start_date = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={'class': INPUT_CSS, 'type': 'date'}),
        label='Data Inicial'
    )
    end_date = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={'class': INPUT_CSS, 'type': 'date'}),
        label='Data Final'
    )
    producer = forms.ModelChoiceField(
        queryset=Producer.objects.none(),
        required=False,
        widget=forms.Select(attrs={'class': SELECT_CSS}),
        label='Produtor'
    )
    agent = forms.ModelChoiceField(
        queryset=Agent.objects.none(),
        required=False,
        widget=forms.Select(attrs={'class': SELECT_CSS}),
        label='Agente'
    )

    def __init__(self, tenant=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if tenant:
            self.fields['producer'].queryset = Producer.objects.filter(tenant=tenant, is_active=True)
            self.fields['agent'].queryset = Agent.objects.filter(tenant=tenant, is_active=True)
