'''
Views for tenant onboarding, brokerage switching, and user management in SCSI.
'''

from django.contrib import messages
from django.contrib.auth import login
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import FormView, ListView, TemplateView, UpdateView
from tenants.forms import TenantOnboardingForm, TenantUserInviteForm, TenantUserUpdateRoleForm
from tenants.models import Tenant, TenantMembership, TenantMembershipRole
from tenants.permissions import AdminRequiredMixin, ManagerRequiredMixin, TenantRequiredMixin


class OnboardingView(FormView):
    '''
    Onboarding view for new brokerage creation with automatic Free plan (RF-02).
    '''
    template_name = 'tenants/onboarding.html'
    form_class = TenantOnboardingForm
    success_url = reverse_lazy('tenants:dashboard')

    def form_valid(self, form):
        tenant, user, membership = form.save()

        # Log in newly created or affiliated user
        login(self.request, user)
        self.request.session['active_tenant_id'] = str(tenant.id)

        messages.success(
            self.request,
            f'Parabéns! Sua corretora "{tenant.name}" foi cadastrada com sucesso no plano gratuito.'
        )
        return redirect(self.get_success_url())


class TenantDashboardView(TenantRequiredMixin, TemplateView):
    '''
    Main dashboard for the active brokerage.
    Includes live counts and CRM sales funnel metrics.
    '''
    template_name = 'tenants/dashboard.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        tenant = self.request.tenant
        membership = self.request.tenant_membership

        context['tenant'] = tenant
        context['membership'] = membership
        context['total_members'] = TenantMembership.objects.filter(
            tenant=tenant,
            is_active=True
        ).count()

        # Operational counts (safe lazy imports or conditional models)
        from clients.models import Client
        from insurance.models import Proposal, Policy
        from claims.models import Claim
        from crm.models import Negotiation, NegotiationStatus, Pipeline
        from crm.services import CRMService
        from decimal import Decimal
        from django.db.models import Sum

        context['total_clients'] = Client.objects.filter(tenant=tenant).count()
        context['total_proposals'] = Proposal.objects.filter(tenant=tenant).count()
        context['total_active_policies'] = Policy.objects.filter(tenant=tenant, status='ACTIVE').count()
        context['total_open_claims'] = Claim.objects.filter(tenant=tenant, status__in=['OPEN', 'ANALYSIS']).count()

        # CRM Metrics
        active_negs = Negotiation.objects.filter(tenant=tenant, status=NegotiationStatus.OPEN)
        context['total_crm_negotiations'] = active_negs.count()
        pipe_sum = active_negs.aggregate(total=Sum('value_amount'))['total']
        context['crm_pipeline_value'] = pipe_sum or Decimal('0.00')

        # Funnel metrics from default pipeline
        default_pipe = Pipeline.objects.filter(tenant=tenant, is_default=True).first() or Pipeline.objects.filter(tenant=tenant).first()
        if default_pipe:
            context['default_pipeline'] = default_pipe
            context['funnel_metrics'] = CRMService.get_funnel_metrics(default_pipe, tenant)

        # Commissions & Repasses Metrics (Sprint 7)
        from commissions.models import Commission, CommissionSettlement, SettlementStatus
        comm_sum = Commission.objects.filter(tenant=tenant).aggregate(total=Sum('commission_amount'))['total']
        context['total_commission_amount'] = comm_sum or Decimal('0.00')

        pending_settlements_qs = CommissionSettlement.objects.filter(tenant=tenant, status=SettlementStatus.PENDING)
        context['pending_settlements_count'] = pending_settlements_qs.count()
        context['pending_settlements_amount'] = pending_settlements_qs.aggregate(total=Sum('settlement_amount'))['total'] or Decimal('0.00')

        paid_settlements_sum = CommissionSettlement.objects.filter(tenant=tenant, status=SettlementStatus.PAID).aggregate(total=Sum('settlement_amount'))['total']
        context['paid_settlements_amount'] = paid_settlements_sum or Decimal('0.00')

        return context


class TenantUserListView(ManagerRequiredMixin, ListView):
    '''
    List of users affiliated with the active brokerage (RF-03).
    Strictly scoped to request.tenant.
    '''
    model = TenantMembership
    template_name = 'tenants/user_list.html'
    context_object_name = 'memberships'
    paginate_by = 20

    def get_queryset(self):
        # Strict tenant isolation
        return TenantMembership.objects.filter(
            tenant=self.request.tenant
        ).select_related('user').order_by('-is_active', 'role', 'user__first_name')


class TenantUserInviteView(AdminRequiredMixin, FormView):
    '''
    Add or invite a new member to the active brokerage (RF-03).
    '''
    template_name = 'tenants/user_invite.html'
    form_class = TenantUserInviteForm
    success_url = reverse_lazy('tenants:user_list')

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['tenant'] = self.request.tenant
        return kwargs

    def form_valid(self, form):
        membership = form.save()
        messages.success(
            self.request,
            f'Usuário "{membership.user.email}" vinculado com sucesso com papel de {membership.get_role_display()}.'
        )
        return redirect(self.get_success_url())


class TenantUserUpdateRoleView(AdminRequiredMixin, UpdateView):
    '''
    Update a member's role or active status.
    Enforces that user from Tenant A cannot update or even view a membership from Tenant B.
    '''
    model = TenantMembership
    form_class = TenantUserUpdateRoleForm
    template_name = 'tenants/user_edit.html'
    success_url = reverse_lazy('tenants:user_list')
    context_object_name = 'target_membership'

    def get_queryset(self):
        # Prevent any access across tenants: query must match request.tenant
        return TenantMembership.objects.filter(tenant=self.request.tenant).select_related('user')

    def form_valid(self, form):
        target = self.get_object()

        # Prevent removing or deactivating the last active OWNER of the tenant
        if target.role == TenantMembershipRole.OWNER and (
            form.cleaned_data['role'] != TenantMembershipRole.OWNER or not form.cleaned_data['is_active']
        ):
            other_owners = TenantMembership.objects.filter(
                tenant=self.request.tenant,
                role=TenantMembershipRole.OWNER,
                is_active=True
            ).exclude(pk=target.pk).exists()

            if not other_owners:
                messages.error(
                    self.request,
                    'Operação bloqueada: A corretora precisa ter pelo menos um Proprietário ativo.'
                )
                return self.form_invalid(form)

        messages.success(self.request, f'Permissões de "{target.user.email}" atualizadas com sucesso.')
        return super().form_valid(form)


class TenantSwitchView(View):
    '''
    Switch the user's active tenant session to another brokerage where they hold active membership.
    '''

    def get(self, request, tenant_id, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('accounts:login')

        # Validate that user actually possesses an active membership in the target tenant
        membership = get_object_or_404(
            TenantMembership,
            user=request.user,
            tenant_id=tenant_id,
            is_active=True,
            tenant__is_active=True
        )

        request.session['active_tenant_id'] = str(membership.tenant.id)
        messages.info(request, f'Contexto alterado para a corretora: {membership.tenant.name}')
        return redirect('tenants:dashboard')
