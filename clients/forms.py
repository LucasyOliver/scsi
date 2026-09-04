'''
Forms for Client management in SCSI.
Styled with ConcreteOS design system tokens.
'''

from django import forms
from clients.models import Client, PersonType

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


class ClientForm(forms.ModelForm):
    '''
    Form to create or update Client records scoped to Tenant.
    '''

    class Meta:
        model = Client
        fields = [
            'name', 'person_type', 'tax_id', 'email', 'phone', 'birth_date',
            'address_street', 'address_number', 'address_complement',
            'address_neighborhood', 'address_city', 'address_state', 'address_zip_code',
            'notes', 'is_active'
        ]
        widgets = {
            'name': forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': 'Nome completo ou Razão Social'}),
            'person_type': forms.Select(attrs={'class': SELECT_CSS}),
            'tax_id': forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': '000.000.000-00 ou 00.000.000/0001-00'}),
            'email': forms.EmailInput(attrs={'class': INPUT_CSS, 'placeholder': 'cliente@email.com'}),
            'phone': forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': '(11) 99999-9999'}),
            'birth_date': forms.DateInput(attrs={'class': INPUT_CSS, 'type': 'date'}),
            'address_street': forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': 'Rua, Avenida...'}),
            'address_number': forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': '123'}),
            'address_complement': forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': 'Apto 42, Bloco B'}),
            'address_neighborhood': forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': 'Bairro'}),
            'address_city': forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': 'Cidade'}),
            'address_state': forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': 'UF (ex: SP)'}),
            'address_zip_code': forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': '00000-000'}),
            'notes': forms.Textarea(attrs={'class': TEXTAREA_CSS, 'rows': 3, 'placeholder': 'Informações adicionais, preferências de contato...'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'h-4 w-4 rounded border-black/20 text-[#166534] focus:ring-[#166534]'}),
        }

    def __init__(self, tenant=None, *args, **kwargs):
        self.tenant = tenant
        super().__init__(*args, **kwargs)

    def clean_tax_id(self):
        tax_id = self.cleaned_data.get('tax_id', '').strip()
        if not tax_id:
            return ''

        digits = ''.join(c for c in tax_id if c.isdigit())
        person_type = self.cleaned_data.get('person_type')

        if person_type == PersonType.INDIVIDUAL and len(digits) not in (0, 11):
            raise forms.ValidationError('CPF deve conter exatamente 11 dígitos numéricos.')
        elif person_type == PersonType.COMPANY and len(digits) not in (0, 14):
            raise forms.ValidationError('CNPJ deve conter exatamente 14 dígitos numéricos.')

        # Check tenant-scoped uniqueness
        if self.tenant:
            qs = Client.objects.filter(tenant=self.tenant, tax_id=tax_id)
            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise forms.ValidationError('Já existe um cliente cadastrado com este documento nesta corretora.')

        return tax_id
