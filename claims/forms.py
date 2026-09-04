'''
Forms for Claims domain entities.
Styled with ConcreteOS design system tokens.
Enforces strict claim -> covered item -> policy tenant consistency (Sprint 5).
'''

from django import forms
from claims.models import Claim, ClaimStatus
from insurance.models import CoveredItem, Policy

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


class ClaimForm(forms.ModelForm):
    '''
    Form to register or update an Insurance Claim (Sinistro).
    Validates strictly that the selected covered item belongs to the given policy.
    '''

    class Meta:
        model = Claim
        fields = [
            'policy',
            'covered_item',
            'claim_number',
            'status',
            'event_date',
            'reported_at',
            'amount',
            'deductible_paid',
            'description',
            'notes',
        ]
        widgets = {
            'policy': forms.Select(attrs={'class': SELECT_CSS}),
            'covered_item': forms.Select(attrs={'class': SELECT_CSS}),
            'claim_number': forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': 'Ex: SIN-2026-0001'}),
            'status': forms.Select(attrs={'class': SELECT_CSS}),
            'event_date': forms.DateInput(attrs={'class': INPUT_CSS, 'type': 'date'}),
            'reported_at': forms.DateTimeInput(
                format='%Y-%m-%dT%H:%M',
                attrs={'class': INPUT_CSS, 'type': 'datetime-local'}
            ),
            'amount': forms.NumberInput(attrs={'class': INPUT_CSS, 'step': '0.01', 'placeholder': '0.00'}),
            'deductible_paid': forms.NumberInput(attrs={'class': INPUT_CSS, 'step': '0.01', 'placeholder': '0.00'}),
            'description': forms.Textarea(attrs={'class': TEXTAREA_CSS, 'rows': 3, 'placeholder': 'Descreva detalhadamente a dinâmica do evento / sinistro...'}),
            'notes': forms.Textarea(attrs={'class': TEXTAREA_CSS, 'rows': 2, 'placeholder': 'Observações internas e acompanhamento do processo...'}),
        }

    def __init__(self, tenant=None, policy_id=None, *args, **kwargs):
        self.tenant = tenant
        super().__init__(*args, **kwargs)

        if tenant:
            self.fields['policy'].queryset = Policy.objects.filter(tenant=tenant)
            self.fields['covered_item'].queryset = CoveredItem.objects.filter(tenant=tenant)

        # Contextual filtering: if policy_id is provided, filter covered items to that policy
        effective_policy_id = policy_id or (self.instance.policy_id if self.instance.pk else None)
        if effective_policy_id:
            if tenant:
                self.fields['covered_item'].queryset = CoveredItem.objects.filter(
                    tenant=tenant,
                    policy_id=effective_policy_id
                )
            if policy_id:
                self.fields['policy'].initial = policy_id

    def clean(self):
        cleaned_data = super().clean()
        policy = cleaned_data.get('policy')
        covered_item = cleaned_data.get('covered_item')
        claim_number = cleaned_data.get('claim_number', '').strip() if cleaned_data.get('claim_number') else ''

        # Strict validation: covered_item must belong to policy
        if policy and covered_item:
            if covered_item.policy_id != policy.id:
                self.add_error(
                    'covered_item',
                    'O item coberto selecionado não pertence à apólice informada.'
                )

            if self.tenant:
                if policy.tenant_id != self.tenant.id:
                    self.add_error('policy', 'A apólice informada pertence a outro tenant.')
                if covered_item.tenant_id != self.tenant.id:
                    self.add_error('covered_item', 'O item coberto informado pertence a outro tenant.')

        # Unique claim_number per tenant
        if self.tenant and claim_number:
            qs = Claim.objects.filter(tenant=self.tenant, claim_number__iexact=claim_number)
            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                self.add_error('claim_number', 'Já existe um sinistro registrado com este número nesta corretora.')

        return cleaned_data
