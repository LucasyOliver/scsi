'''
Forms for Insurer management in SCSI.
Styled with ConcreteOS design system tokens.
'''

from django import forms
from insurers.models import Insurer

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


class InsurerForm(forms.ModelForm):
    '''
    Form to create or update Insurer partner records scoped to Tenant.
    '''

    class Meta:
        model = Insurer
        fields = [
            'name', 'legal_name', 'tax_id', 'code', 'email',
            'phone', 'portal_url', 'notes', 'is_active'
        ]
        widgets = {
            'name': forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': 'Nome comercial (ex: Porto Seguro)'}),
            'legal_name': forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': 'Razão Social registrada'}),
            'tax_id': forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': '00.000.000/0001-00'}),
            'code': forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': 'Código SUSEP ou código interno'}),
            'email': forms.EmailInput(attrs={'class': INPUT_CSS, 'placeholder': 'operacional@seguradora.com.br'}),
            'phone': forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': '0800 000 0000'}),
            'portal_url': forms.URLInput(attrs={'class': INPUT_CSS, 'placeholder': 'https://portal.seguradora.com.br'}),
            'notes': forms.Textarea(attrs={'class': TEXTAREA_CSS, 'rows': 3, 'placeholder': 'Procedimentos de transmissão, canais de suporte, comissões padrão...'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'h-4 w-4 rounded border-black/20 text-[#166534] focus:ring-[#166534]'}),
        }

    def __init__(self, tenant=None, *args, **kwargs):
        self.tenant = tenant
        super().__init__(*args, **kwargs)

    def clean_name(self):
        name = self.cleaned_data['name'].strip()
        if self.tenant:
            qs = Insurer.objects.filter(tenant=self.tenant, name__iexact=name)
            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise forms.ValidationError('Já existe uma seguradora com este nome cadastrada nesta corretora.')
        return name
