'''
Forms for authentication, user profiles, and password recovery in SCSI.
All widgets are styled with ConcreteOS design system tokens.
'''

import logging
from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth.forms import (
    PasswordChangeForm,
    PasswordResetForm,
    SetPasswordForm,
)
from django.core.cache import cache
from accounts.models import CustomUser

logger = logging.getLogger(__name__)

# Common CSS classes for form widgets adhering to design_system/design-system.html
INPUT_CSS = (
    'w-full px-3.5 py-2.5 bg-white border border-black/10 rounded-[10px] '
    'text-sm text-[#0E0E0E] placeholder:text-[#6B7280] '
    'focus:outline-none focus:ring-2 focus:ring-[#166534] focus:border-transparent '
    'transition-all duration-150'
)


class EmailAuthenticationForm(forms.Form):
    '''
    Authentication form requiring email and password.
    Includes rate-limiting (brute force protection) via cache (PRD Section 18.5).
    '''

    email = forms.EmailField(
        label='E-mail',
        widget=forms.EmailInput(attrs={
            'class': INPUT_CSS,
            'placeholder': 'nome@corretora.com.br',
            'autocomplete': 'email',
            'autofocus': True,
        })
    )
    password = forms.CharField(
        label='Senha',
        strip=False,
        widget=forms.PasswordInput(attrs={
            'class': INPUT_CSS,
            'placeholder': '••••••••',
            'autocomplete': 'current-password',
        })
    )

    def __init__(self, request=None, *args, **kwargs):
        self.request = request
        self.user_cache = None
        super().__init__(*args, **kwargs)

    def clean(self):
        email = self.cleaned_data.get('email')
        password = self.cleaned_data.get('password')

        if email and password:
            email_normalized = email.lower().strip()
            cache_key = f'login_attempts_{email_normalized}'
            attempts = cache.get(cache_key, 0)

            # Brute force check: 5 failed attempts locks for 15 minutes
            if attempts >= 5:
                logger.warning('Tentativa de login bloqueada por excesso de tentativas para: %s', email_normalized)
                raise forms.ValidationError(
                    'Conta temporariamente bloqueada por excesso de tentativas incorretas. '
                    'Por favor, tente novamente em 15 minutos ou recupere sua senha.'
                )

            self.user_cache = authenticate(
                self.request,
                username=email_normalized,
                password=password
            )

            if self.user_cache is None:
                # Increment failed attempts counter (TTL: 900 seconds = 15 min)
                cache.set(cache_key, attempts + 1, timeout=900)
                logger.info('Falha de autenticação registrada para: %s', email_normalized)
                raise forms.ValidationError('E-mail ou senha incorretos. Verifique suas credenciais.')
            elif not self.user_cache.is_active:
                raise forms.ValidationError('Esta conta está inativa. Entre em contato com o administrador.')

            # Reset failed attempts on success
            cache.delete(cache_key)

        return self.cleaned_data

    def get_user(self):
        return self.user_cache


class CustomPasswordResetForm(PasswordResetForm):
    '''
    Password reset form requesting user email, styled with design system.
    '''

    email = forms.EmailField(
        label='E-mail cadastrado',
        max_length=254,
        widget=forms.EmailInput(attrs={
            'class': INPUT_CSS,
            'placeholder': 'seu-email@corretora.com.br',
            'autocomplete': 'email',
            'autofocus': True,
        })
    )


class CustomSetPasswordForm(SetPasswordForm):
    '''
    Form to enter a new password during the reset flow.
    '''

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs['class'] = INPUT_CSS


class CustomPasswordChangeForm(PasswordChangeForm):
    '''
    Form for authenticated users to change their password.
    '''

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs['class'] = INPUT_CSS


class UserProfileForm(forms.ModelForm):
    '''
    Form to update user profile information.
    '''

    class Meta:
        model = CustomUser
        fields = ['first_name', 'last_name', 'phone']
        widgets = {
            'first_name': forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': 'Nome'}),
            'last_name': forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': 'Sobrenome'}),
            'phone': forms.TextInput(attrs={'class': INPUT_CSS, 'placeholder': '(11) 99999-9999'}),
        }
