'''
Forms for tenant onboarding, brokerage management, and user invitations in SCSI.
All widgets are styled with ConcreteOS design system tokens.
'''

from django import forms
from django.db import transaction
from accounts.models import CustomUser
from tenants.models import Tenant, TenantMembership, TenantMembershipRole, TenantPlan
from tenants.validators import format_cnpj, is_valid_cnpj, validate_legal_name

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


class TenantOnboardingForm(forms.Form):
    '''
    Onboarding form to create a new Tenant and register its initial Owner (RF-02).
    Assigns Free plan automatically.
    '''

    # User fields
    user_email = forms.EmailField(
        label='E-mail do Administrador / Titular',
        widget=forms.EmailInput(attrs={'class': INPUT_CSS, 'placeholder': 'voce@suacorretora.com.br'})
    )
    user_password = forms.CharField(
        label='Senha de Acesso',
        widget=forms.PasswordInput(attrs={'class': INPUT_CSS, 'placeholder': '••••••••'})
    )
    user_first_name = forms.CharField(
        label='Nome',
        max_length=150,
        widget=forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': 'Nome'})
    )
    user_last_name = forms.CharField(
        label='Sobrenome',
        max_length=150,
        widget=forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': 'Sobrenome'})
    )

    # Tenant fields
    tenant_name = forms.CharField(
        label='Nome Fantasia da Corretora',
        max_length=255,
        widget=forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': 'Ex: Seguro Fácil Corretora'})
    )
    tenant_legal_name = forms.CharField(
        label='Razão Social',
        max_length=255,
        widget=forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': 'Ex: Seguro Fácil Corretagem de Seguros Ltda'})
    )
    tenant_tax_id = forms.CharField(
        label='CNPJ da Corretora',
        max_length=20,
        widget=forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': '00.000.000/0001-00'})
    )
    tenant_phone = forms.CharField(
        label='Telefone Comercial',
        max_length=30,
        required=False,
        widget=forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': '(11) 3333-0000'})
    )

    def clean_tenant_name(self):
        name = self.cleaned_data.get('tenant_name', '').strip()
        if len(name) < 2:
            raise forms.ValidationError('O Nome Fantasia da corretora deve conter no mínimo 2 caracteres.')
        return name

    def clean_tenant_legal_name(self):
        legal_name = self.cleaned_data.get('tenant_legal_name', '').strip()
        validate_legal_name(legal_name)
        return legal_name

    def clean_tenant_tax_id(self):
        tax_id = self.cleaned_data.get('tenant_tax_id', '').strip()
        digits = ''.join(c for c in tax_id if c.isdigit())
        if len(digits) != 14:
            raise forms.ValidationError('CNPJ inválido. Um CNPJ válido deve conter exatamente 14 dígitos numéricos.')
        if not is_valid_cnpj(digits):
            raise forms.ValidationError('CNPJ inválido. Os dígitos verificadores informados são inconsistentes.')

        formatted = format_cnpj(digits)
        if Tenant.objects.filter(tax_id__in=[tax_id, digits, formatted]).exists():
            raise forms.ValidationError('Já existe uma corretora cadastrada com este CNPJ.')
        return formatted

    def clean_user_email(self):
        email = self.cleaned_data.get('user_email', '').lower().strip()
        return email

    def clean(self):
        cleaned_data = super().clean()
        email = cleaned_data.get('user_email')
        password = cleaned_data.get('user_password')
        if email and password:
            existing_user = CustomUser.objects.filter(email=email).first()
            if existing_user and not existing_user.check_password(password):
                self.add_error(
                    'user_password',
                    'Este e-mail já possui uma conta no SCSI. Informe a senha cadastrada para vincular sua nova corretora.'
                )
        return cleaned_data

    @transaction.atomic
    def save(self, user=None):
        email = self.cleaned_data['user_email']
        password = self.cleaned_data['user_password']
        first_name = self.cleaned_data['user_first_name']
        last_name = self.cleaned_data['user_last_name']

        # Determine user
        if user and user.is_authenticated:
            target_user = user
        else:
            target_user = CustomUser.objects.filter(email=email).first()
            if not target_user:
                target_user = CustomUser.objects.create_user(
                    email=email,
                    password=password,
                    first_name=first_name,
                    last_name=last_name
                )

        # Create Tenant with Free plan automatically applied (RF-02)
        tenant = Tenant.objects.create(
            name=self.cleaned_data['tenant_name'],
            legal_name=self.cleaned_data['tenant_legal_name'],
            tax_id=self.cleaned_data['tenant_tax_id'],
            phone=self.cleaned_data.get('tenant_phone', ''),
            plan=TenantPlan.FREE,
            is_active=True
        )

        # Create Owner Membership (RF-02)
        membership = TenantMembership.objects.create(
            tenant=tenant,
            user=target_user,
            role=TenantMembershipRole.OWNER,
            is_active=True
        )

        return tenant, target_user, membership


class TenantUserInviteForm(forms.Form):
    '''
    Form to invite or add a user to the current brokerage (RF-03).
    '''

    email = forms.EmailField(
        label='E-mail do Membro',
        widget=forms.EmailInput(attrs={'class': INPUT_CSS, 'placeholder': 'colega@corretora.com.br'})
    )
    first_name = forms.CharField(
        label='Nome',
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': 'Nome'})
    )
    last_name = forms.CharField(
        label='Sobrenome',
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': 'Sobrenome'})
    )
    role = forms.ChoiceField(
        label='Papel / Função',
        choices=TenantMembershipRole.choices,
        initial=TenantMembershipRole.OPERATIONAL,
        widget=forms.Select(attrs={'class': SELECT_CSS})
    )

    def __init__(self, tenant=None, *args, **kwargs):
        self.tenant = tenant
        super().__init__(*args, **kwargs)

    def clean_email(self):
        email = self.cleaned_data['email'].lower().strip()
        if self.tenant:
            existing = TenantMembership.objects.filter(
                tenant=self.tenant,
                user__email=email
            ).exists()
            if existing:
                raise forms.ValidationError('Este usuário já possui vínculo cadastrado nesta corretora.')
        return email

    @transaction.atomic
    def save(self):
        email = self.cleaned_data['email']
        role = self.cleaned_data['role']
        first_name = self.cleaned_data.get('first_name', '')
        last_name = self.cleaned_data.get('last_name', '')

        user = CustomUser.objects.filter(email=email).first()
        if not user:
            # Create user with unusable password; user will use password reset or invite link
            user = CustomUser.objects.create_user(
                email=email,
                password=None,
                first_name=first_name,
                last_name=last_name
            )

        membership = TenantMembership.objects.create(
            tenant=self.tenant,
            user=user,
            role=role,
            is_active=True
        )
        return membership


class TenantUserUpdateRoleForm(forms.ModelForm):
    '''
    Form to update a member's role and active status.
    '''

    role = forms.ChoiceField(
        label='Papel / Função',
        choices=TenantMembershipRole.choices,
        widget=forms.Select(attrs={'class': SELECT_CSS})
    )
    is_active = forms.BooleanField(
        label='Acesso Ativo na Corretora',
        required=False,
        widget=forms.CheckboxInput(attrs={'class': 'h-4 w-4 rounded border-black/20 text-[#166534] focus:ring-[#166534]'})
    )

    class Meta:
        model = TenantMembership
        fields = ['role', 'is_active']
