'''
Forms for tenant onboarding, brokerage management, and user invitations in SCSI.
All widgets are styled with ConcreteOS design system tokens.
'''

from django import forms
from django.db import transaction
from accounts.models import CustomUser
from tenants.models import Tenant, TenantMembership, TenantMembershipRole, TenantPlan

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

    def clean_tenant_tax_id(self):
        tax_id = self.cleaned_data['tenant_tax_id']
        digits = ''.join(c for c in tax_id if c.isdigit())
        if len(digits) != 14:
            raise forms.ValidationError('CNPJ inválido. Um CNPJ válido deve conter exatamente 14 dígitos.')
        if Tenant.objects.filter(tax_id=tax_id).exists() or Tenant.objects.filter(tax_id=digits).exists():
            raise forms.ValidationError('Já existe uma corretora cadastrada com este CNPJ.')
        return tax_id

    def clean_user_email(self):
        email = self.cleaned_data['user_email'].lower().strip()
        if CustomUser.objects.filter(email=email).exists():
            # If user already exists, they will be affiliated as owner to the new tenant
            pass
        return email

    @transaction.atomic
    def save(self):
        email = self.cleaned_data['user_email']
        password = self.cleaned_data['user_password']
        first_name = self.cleaned_data['user_first_name']
        last_name = self.cleaned_data['user_last_name']

        # Get or create user
        user = CustomUser.objects.filter(email=email).first()
        if not user:
            user = CustomUser.objects.create_user(
                email=email,
                password=password,
                first_name=first_name,
                last_name=last_name
            )

        # Create Tenant
        tenant = Tenant.objects.create(
            name=self.cleaned_data['tenant_name'],
            legal_name=self.cleaned_data['tenant_legal_name'],
            tax_id=self.cleaned_data['tenant_tax_id'],
            phone=self.cleaned_data.get('tenant_phone', ''),
            plan=TenantPlan.FREE,
            is_active=True
        )

        # Create Owner Membership
        membership = TenantMembership.objects.create(
            tenant=tenant,
            user=user,
            role=TenantMembershipRole.OWNER,
            is_active=True
        )

        return tenant, user, membership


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
