'''
Views for authentication, session management, password reset, and user profile in SCSI.
'''

from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import (
    PasswordChangeDoneView,
    PasswordChangeView,
    PasswordResetCompleteView,
    PasswordResetConfirmView,
    PasswordResetDoneView,
    PasswordResetView,
)
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import FormView, TemplateView, UpdateView
from accounts.forms import (
    CustomPasswordChangeForm,
    CustomPasswordResetForm,
    CustomSetPasswordForm,
    EmailAuthenticationForm,
    UserProfileForm,
)


class LoginView(FormView):
    '''
    Authentication view using email and password with rate limiting.
    '''
    template_name = 'accounts/login.html'
    form_class = EmailAuthenticationForm
    success_url = reverse_lazy('tenants:dashboard')

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect(self.get_success_url())
        return super().dispatch(request, *args, **kwargs)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['request'] = self.request
        return kwargs

    def form_valid(self, form):
        user = form.get_user()
        login(self.request, user)

        # Store primary active tenant in session
        first_membership = user.tenant_memberships.filter(
            is_active=True,
            tenant__is_active=True
        ).first()

        if first_membership:
            self.request.session['active_tenant_id'] = str(first_membership.tenant.id)

        next_url = self.request.GET.get('next')
        if next_url:
            return redirect(next_url)

        messages.success(self.request, f'Bem-vindo de volta, {user.get_short_name()}!')
        return super().form_valid(form)


class LogoutView(View):
    '''
    Logout view ending user session and redirecting to login.
    '''

    def get(self, request, *args, **kwargs):
        logout(request)
        messages.info(request, 'Você encerrou sua sessão com segurança.')
        return redirect('accounts:login')

    def post(self, request, *args, **kwargs):
        logout(request)
        messages.info(request, 'Você encerrou sua sessão com segurança.')
        return redirect('accounts:login')


class UserProfileView(LoginRequiredMixin, FormView):
    '''
    View for users to inspect and update their profile details.
    '''
    template_name = 'accounts/profile.html'
    form_class = UserProfileForm
    success_url = reverse_lazy('accounts:profile')

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['instance'] = self.request.user
        return kwargs

    def form_valid(self, form):
        form.save()
        messages.success(self.request, 'Seus dados de perfil foram atualizados com sucesso.')
        return super().form_valid(form)


class CustomPasswordResetView(PasswordResetView):
    '''
    Password recovery view initiating reset email.
    '''
    template_name = 'accounts/password_reset_form.html'
    form_class = CustomPasswordResetForm
    email_template_name = 'accounts/password_reset_email.html'
    subject_template_name = 'accounts/password_reset_subject.txt'
    success_url = reverse_lazy('accounts:password_reset_done')


class CustomPasswordResetDoneView(PasswordResetDoneView):
    '''
    Confirmation that password recovery email has been sent.
    '''
    template_name = 'accounts/password_reset_done.html'


class CustomPasswordResetConfirmView(PasswordResetConfirmView):
    '''
    View allowing user to set a new password via secure token.
    '''
    template_name = 'accounts/password_reset_confirm.html'
    form_class = CustomSetPasswordForm
    success_url = reverse_lazy('accounts:password_reset_complete')


class CustomPasswordResetCompleteView(PasswordResetCompleteView):
    '''
    Notification that password has been successfully reset.
    '''
    template_name = 'accounts/password_reset_complete.html'


class CustomPasswordChangeView(PasswordChangeView):
    '''
    View for logged-in users to update their password.
    '''
    template_name = 'accounts/password_change_form.html'
    form_class = CustomPasswordChangeForm
    success_url = reverse_lazy('accounts:password_change_done')


class CustomPasswordChangeDoneView(PasswordChangeDoneView):
    '''
    Confirmation of password update.
    '''
    template_name = 'accounts/password_change_done.html'
