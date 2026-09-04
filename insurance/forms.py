'''
Forms for Insurance domain entities (Sprint 3: InsuranceBranch).
Styled with ConcreteOS design system tokens.
'''

from django import forms
from insurance.models import InsuranceBranch

INPUT_CSS = (
    'w-full px-3.5 py-2.5 bg-white border border-black/10 rounded-[10px] '
    'text-sm text-[#0E0E0E] placeholder:text-[#6B7280] '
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
