'''
Views for Commissions domain (Agents, Producers, Rules, Commissions, Settlements, Approvals, and Reports).
Fulfills RF-18, RF-19, and Sprint 7 requirements.
Strictly tenant-scoped and RBAC-protected.
'''

import csv
from decimal import Decimal
from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils import timezone
from django.views import View
from django.views.generic import CreateView, DeleteView, DetailView, FormView, ListView, TemplateView, UpdateView

from commissions.forms import (
    AgentForm,
    CommercialReportFilterForm,
    CommissionCalculationForm,
    CommissionRuleForm,
    ProducerForm,
)
from commissions.models import (
    Agent,
    Commission,
    CommissionRule,
    CommissionSettlement,
    CommissionStatus,
    Producer,
    SettlementStatus,
)
from commissions.services import CommissionService
from insurance.models import Policy
from tenants.mixins import TenantScopedQuerySetMixin
from tenants.permissions import AdminRequiredMixin, ManagerRequiredMixin, TenantRequiredMixin


# ==============================================================================
# Agent Views (Sprint 7, RF-18, RF-19)
# ==============================================================================

class AgentListView(AdminRequiredMixin, TenantScopedQuerySetMixin, ListView):
    '''
    List of commercial partner agents within the active tenant.
    '''
    model = Agent
    template_name = 'commissions/agent_list.html'
    context_object_name = 'agents'
    paginate_by = 20

    def get_queryset(self):
        qs = super().get_queryset().prefetch_related('producers')
        q = self.request.GET.get('q', '').strip()
        if q:
            qs = qs.filter(Q(name__icontains=q) | Q(tax_id__icontains=q) | Q(email__icontains=q))
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['query'] = self.request.GET.get('q', '')
        return context


class AgentDetailView(TenantRequiredMixin, TenantScopedQuerySetMixin, DetailView):
    '''
    Detailed view of an agent, showing affiliated producers and settlements.
    '''
    model = Agent
    template_name = 'commissions/agent_detail.html'
    context_object_name = 'agent'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        agent = self.object
        context['producers'] = agent.producers.all()
        context['settlements'] = agent.settlements.select_related('commission__policy').order_by('-created_at')[:20]
        context['rules'] = agent.commission_rules.filter(is_active=True)
        return context


class AgentCreateView(AdminRequiredMixin, CreateView):
    '''
    Create a new commercial partner agent.
    '''
    model = Agent
    form_class = AgentForm
    template_name = 'commissions/agent_form.html'
    success_url = reverse_lazy('commissions:agent_list')

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['tenant'] = self.request.tenant
        return kwargs

    def form_valid(self, form):
        form.instance.tenant = self.request.tenant
        messages.success(self.request, f'Agente "{form.instance.name}" cadastrado com sucesso!')
        return super().form_valid(form)


class AgentUpdateView(AdminRequiredMixin, TenantScopedQuerySetMixin, UpdateView):
    '''
    Update an existing partner agent.
    '''
    model = Agent
    form_class = AgentForm
    template_name = 'commissions/agent_form.html'
    success_url = reverse_lazy('commissions:agent_list')

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['tenant'] = self.request.tenant
        return kwargs

    def form_valid(self, form):
        messages.success(self.request, f'Dados do agente "{form.instance.name}" atualizados com sucesso!')
        return super().form_valid(form)


# ==============================================================================
# Producer Views (Sprint 7, RF-18, RF-19)
# ==============================================================================

class ProducerListView(AdminRequiredMixin, TenantScopedQuerySetMixin, ListView):
    '''
    List of insurance producers within the active tenant.
    '''
    model = Producer
    template_name = 'commissions/producer_list.html'
    context_object_name = 'producers'
    paginate_by = 20

    def get_queryset(self):
        qs = super().get_queryset().select_related('agent', 'user')
        q = self.request.GET.get('q', '').strip()
        agent_id = self.request.GET.get('agent', '').strip()
        if q:
            qs = qs.filter(Q(name__icontains=q) | Q(tax_id__icontains=q) | Q(email__icontains=q))
        if agent_id:
            qs = qs.filter(agent_id=agent_id)
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['agents'] = Agent.objects.filter(tenant=self.request.tenant, is_active=True)
        context['query'] = self.request.GET.get('q', '')
        context['selected_agent'] = self.request.GET.get('agent', '')
        return context


class ProducerDetailView(TenantRequiredMixin, TenantScopedQuerySetMixin, DetailView):
    '''
    Detailed view of a producer, showing production, commissions, and repasses.
    '''
    model = Producer
    template_name = 'commissions/producer_detail.html'
    context_object_name = 'producer'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        producer = self.object
        context['commissions'] = producer.commissions.select_related('policy').order_by('-calculated_at')[:20]
        context['settlements'] = producer.settlements.select_related('commission__policy').order_by('-created_at')[:20]
        context['rules'] = producer.commission_rules.filter(is_active=True)
        return context


class ProducerCreateView(AdminRequiredMixin, CreateView):
    '''
    Create a new insurance producer.
    '''
    model = Producer
    form_class = ProducerForm
    template_name = 'commissions/producer_form.html'
    success_url = reverse_lazy('commissions:producer_list')

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['tenant'] = self.request.tenant
        return kwargs

    def form_valid(self, form):
        form.instance.tenant = self.request.tenant
        messages.success(self.request, f'Produtor "{form.instance.name}" cadastrado com sucesso!')
        return super().form_valid(form)


class ProducerUpdateView(AdminRequiredMixin, TenantScopedQuerySetMixin, UpdateView):
    '''
    Update an existing producer.
    '''
    model = Producer
    form_class = ProducerForm
    template_name = 'commissions/producer_form.html'
    success_url = reverse_lazy('commissions:producer_list')

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['tenant'] = self.request.tenant
        return kwargs

    def form_valid(self, form):
        messages.success(self.request, f'Produtor "{form.instance.name}" atualizado com sucesso!')
        return super().form_valid(form)


# ==============================================================================
# Commission Rule Views (Sprint 7, RF-18)
# ==============================================================================

class CommissionRuleListView(AdminRequiredMixin, TenantScopedQuerySetMixin, ListView):
    '''
    List configurable commission and repasse calculation rules.
    '''
    model = CommissionRule
    template_name = 'commissions/rule_list.html'
    context_object_name = 'rules'
    paginate_by = 25

    def get_queryset(self):
        return super().get_queryset().select_related('insurer', 'branch', 'producer', 'agent').order_by('-priority', '-created_at')


class CommissionRuleCreateView(AdminRequiredMixin, CreateView):
    '''
    Create a new commission or repasse rule.
    '''
    model = CommissionRule
    form_class = CommissionRuleForm
    template_name = 'commissions/rule_form.html'
    success_url = reverse_lazy('commissions:rule_list')

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['tenant'] = self.request.tenant
        return kwargs

    def form_valid(self, form):
        form.instance.tenant = self.request.tenant
        messages.success(self.request, f'Regra "{form.instance.name}" criada com sucesso!')
        return super().form_valid(form)


class CommissionRuleUpdateView(AdminRequiredMixin, TenantScopedQuerySetMixin, UpdateView):
    '''
    Update an existing commission rule.
    '''
    model = CommissionRule
    form_class = CommissionRuleForm
    template_name = 'commissions/rule_form.html'
    success_url = reverse_lazy('commissions:rule_list')

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['tenant'] = self.request.tenant
        return kwargs

    def form_valid(self, form):
        messages.success(self.request, f'Regra "{form.instance.name}" atualizada com sucesso!')
        return super().form_valid(form)


class CommissionRuleDeleteView(ManagerRequiredMixin, TenantScopedQuerySetMixin, DeleteView):
    '''
    Delete a commission rule.
    '''
    model = CommissionRule
    template_name = 'commissions/rule_confirm_delete.html'
    success_url = reverse_lazy('commissions:rule_list')
    context_object_name = 'rule'

    def form_valid(self, form):
        messages.success(self.request, f'Regra "{self.object.name}" removida com sucesso.')
        return super().form_valid(form)


# ==============================================================================
# Commission Views (Brokerage Commissions, Traceability) (Sprint 7, RF-18)
# ==============================================================================

class CommissionListView(TenantRequiredMixin, TenantScopedQuerySetMixin, ListView):
    '''
    List of commissions earned by the brokerage.
    Scoped to current user for producers and agents.
    '''
    model = Commission
    template_name = 'commissions/commission_list.html'
    context_object_name = 'commissions'
    paginate_by = 20

    def get_queryset(self):
        qs = super().get_queryset().select_related('policy__client', 'policy__insurer', 'producer', 'agent')

        membership = getattr(self.request, 'tenant_membership', None)
        if membership and not self.request.user.is_superuser:
            if membership.is_producer:
                qs = qs.filter(Q(producer__user=self.request.user) | Q(producer__email=self.request.user.email))
            elif membership.is_agent:
                qs = qs.filter(Q(agent__user=self.request.user) | Q(agent__email=self.request.user.email))

        q = self.request.GET.get('q', '').strip()
        status = self.request.GET.get('status', '').strip()
        if q:
            qs = qs.filter(
                Q(policy__policy_number__icontains=q) |
                Q(policy__client__name__icontains=q) |
                Q(producer__name__icontains=q)
            )
        if status:
            qs = qs.filter(status=status)

        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        tenant = self.request.tenant
        context['status_choices'] = CommissionStatus.choices
        context['query'] = self.request.GET.get('q', '')
        context['current_status'] = self.request.GET.get('status', '')

        # Summary KPIs
        qs = self.get_queryset()
        context['total_count'] = qs.count()
        context['total_commission_sum'] = sum((c.commission_amount for c in qs), Decimal('0.00'))
        return context


class CommissionDetailView(TenantRequiredMixin, TenantScopedQuerySetMixin, DetailView):
    '''
    Detailed view of a brokerage commission, showing policy info, audit trace, and settlements.
    '''
    model = Commission
    template_name = 'commissions/commission_detail.html'
    context_object_name = 'commission'

    def get_queryset(self):
        return super().get_queryset().select_related('policy__client', 'policy__insurer', 'policy__branch', 'producer', 'agent')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['settlements'] = self.object.settlements.select_related('producer', 'agent', 'approved_by').order_by('-created_at')
        return context


class CommissionCalculateView(ManagerRequiredMixin, FormView):
    '''
    Trigger or recalculate commission for a policy with rule matching and repasses generation.
    '''
    template_name = 'commissions/calculate_form.html'
    form_class = CommissionCalculationForm
    success_url = reverse_lazy('commissions:commission_list')

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['tenant'] = self.request.tenant
        return kwargs

    def get_initial(self):
        initial = super().get_initial()
        policy_id = self.request.GET.get('policy')
        if policy_id:
            policy = Policy.objects.filter(pk=policy_id, tenant=self.request.tenant).first()
            if policy:
                initial['policy'] = policy
        return initial

    def form_valid(self, form):
        policy = form.cleaned_data['policy']
        producer = form.cleaned_data.get('producer')
        agent = form.cleaned_data.get('agent')
        custom_pct = form.cleaned_data.get('custom_percentage')
        overwrite = form.cleaned_data.get('overwrite', True)

        try:
            commission, settlements = CommissionService.calculate_policy_commission(
                policy=policy,
                producer=producer,
                agent=agent,
                custom_percentage=custom_pct,
                overwrite=overwrite
            )
            messages.success(
                self.request,
                f'Comissão da Apólice #{policy.policy_number} calculada com sucesso: '
                f'R$ {commission.commission_amount} ({len(settlements)} repasse(s) gerado(s)).'
            )
            return redirect('commissions:commission_detail', pk=commission.pk)
        except Exception as e:
            messages.error(self.request, f'Erro no cálculo de comissão: {str(e)}')
            return self.form_invalid(form)


# ==============================================================================
# Commission Settlement Views (Repasses & Approvals) (Sprint 7, RF-19)
# ==============================================================================

class CommissionSettlementListView(TenantRequiredMixin, TenantScopedQuerySetMixin, ListView):
    '''
    List of commission settlements (repasses) with status filters and approval actions.
    Scoped to current user for producers and agents.
    '''
    model = CommissionSettlement
    template_name = 'commissions/settlement_list.html'
    context_object_name = 'settlements'
    paginate_by = 25

    def get_queryset(self):
        qs = super().get_queryset().select_related('commission__policy__client', 'producer', 'agent', 'approved_by')

        membership = getattr(self.request, 'tenant_membership', None)
        if membership and not self.request.user.is_superuser:
            if membership.is_producer:
                qs = qs.filter(Q(producer__user=self.request.user) | Q(producer__email=self.request.user.email))
            elif membership.is_agent:
                qs = qs.filter(Q(agent__user=self.request.user) | Q(agent__email=self.request.user.email))

        status = self.request.GET.get('status', '').strip()
        producer_id = self.request.GET.get('producer', '').strip()
        q = self.request.GET.get('q', '').strip()

        if status:
            qs = qs.filter(status=status)
        if producer_id:
            qs = qs.filter(producer_id=producer_id)
        if q:
            qs = qs.filter(
                Q(commission__policy__policy_number__icontains=q) |
                Q(producer__name__icontains=q) |
                Q(agent__name__icontains=q)
            )

        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        tenant = self.request.tenant
        context['status_choices'] = SettlementStatus.choices
        context['producers'] = Producer.objects.filter(tenant=tenant, is_active=True)
        context['current_status'] = self.request.GET.get('status', '')
        context['current_producer_id'] = self.request.GET.get('producer', '')
        context['query'] = self.request.GET.get('q', '')

        # KPI Cards
        qs = self.get_queryset()
        context['total_settlements_count'] = qs.count()
        context['total_settlements_amount'] = sum((s.settlement_amount for s in qs), Decimal('0.00'))
        context['pending_amount'] = sum((s.settlement_amount for s in qs.filter(status=SettlementStatus.PENDING)), Decimal('0.00'))
        context['approved_amount'] = sum((s.settlement_amount for s in qs.filter(status=SettlementStatus.APPROVED)), Decimal('0.00'))
        context['paid_amount'] = sum((s.settlement_amount for s in qs.filter(status=SettlementStatus.PAID)), Decimal('0.00'))
        return context


class CommissionSettlementDetailView(TenantRequiredMixin, TenantScopedQuerySetMixin, DetailView):
    '''
    Detailed view of a single settlement (repasse).
    '''
    model = CommissionSettlement
    template_name = 'commissions/settlement_detail.html'
    context_object_name = 'settlement'

    def get_queryset(self):
        return super().get_queryset().select_related(
            'commission__policy__client',
            'commission__policy__insurer',
            'producer',
            'agent',
            'approved_by'
        )


class CommissionSettlementApproveView(ManagerRequiredMixin, View):
    '''
    Approves a pending settlement (repasse).
    RBAC: OWNER or MANAGER only (docs/permissions_matrix.md 3.5).
    '''

    def post(self, request, pk, *args, **kwargs):
        settlement = get_object_or_404(CommissionSettlement, pk=pk, tenant=request.tenant)
        try:
            CommissionService.approve_settlement(settlement, request.user)
            messages.success(request, f'Repasse #{settlement.pk} aprovado com sucesso!')
        except (PermissionDenied, ValidationError) as e:
            messages.error(request, f'Não foi possível aprovar: {str(e)}')
        return redirect(request.META.get('HTTP_REFERER', 'commissions:settlement_list'))


class CommissionSettlementPayView(TenantRequiredMixin, View):
    '''
    Marks an approved settlement as paid.
    RBAC: OWNER only (docs/permissions_matrix.md 3.5).
    '''

    def post(self, request, pk, *args, **kwargs):
        settlement = get_object_or_404(CommissionSettlement, pk=pk, tenant=request.tenant)
        try:
            CommissionService.mark_settlement_paid(settlement, request.user)
            messages.success(request, f'Repasse #{settlement.pk} marcado como pago!')
        except (PermissionDenied, ValidationError) as e:
            messages.error(request, f'Não foi possível registrar pagamento: {str(e)}')
        return redirect(request.META.get('HTTP_REFERER', 'commissions:settlement_list'))


class CommissionSettlementBatchApproveView(ManagerRequiredMixin, View):
    '''
    Approves multiple settlements in batch.
    '''

    def post(self, request, *args, **kwargs):
        ids = request.POST.getlist('selected_ids')
        if not ids:
            messages.warning(request, 'Nenhum repasse selecionado para aprovação em lote.')
            return redirect('commissions:settlement_list')

        settlements = CommissionSettlement.objects.filter(
            pk__in=ids,
            tenant=request.tenant,
            status=SettlementStatus.PENDING
        )
        approved_count = 0
        for s in settlements:
            try:
                CommissionService.approve_settlement(s, request.user)
                approved_count += 1
            except Exception:
                pass

        messages.success(request, f'{approved_count} repasse(s) aprovado(s) com sucesso em lote.')
        return redirect('commissions:settlement_list')


# ==============================================================================
# Commercial Reports Views (Sprint 7, RF-18, RF-19, RF-22)
# ==============================================================================

class CommercialReportView(TenantRequiredMixin, TemplateView):
    '''
    Commercial intelligence and commission reports dashboard.
    Visualizes production, brokerage commissions, repasses to producers, and net margins.
    '''
    template_name = 'commissions/report.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        tenant = self.request.tenant

        start_date_str = self.request.GET.get('start_date')
        end_date_str = self.request.GET.get('end_date')
        producer_id = self.request.GET.get('producer')
        agent_id = self.request.GET.get('agent')

        # Scope for producers
        membership = getattr(self.request, 'tenant_membership', None)
        if membership and not self.request.user.is_superuser:
            if membership.is_producer:
                prod = Producer.objects.filter(
                    Q(user=self.request.user) | Q(email=self.request.user.email),
                    tenant=tenant
                ).first()
                if prod:
                    producer_id = str(prod.id)
            elif membership.is_agent:
                ag = Agent.objects.filter(
                    Q(user=self.request.user) | Q(email=self.request.user.email),
                    tenant=tenant
                ).first()
                if ag:
                    agent_id = str(ag.id)

        start_date = None
        end_date = None
        if start_date_str:
            try:
                start_date = timezone.datetime.strptime(start_date_str, '%Y-%m-%d').date()
            except ValueError:
                pass
        if end_date_str:
            try:
                end_date = timezone.datetime.strptime(end_date_str, '%Y-%m-%d').date()
            except ValueError:
                pass

        report_data = CommissionService.get_commercial_report_data(
            tenant=tenant,
            start_date=start_date,
            end_date=end_date,
            producer_id=producer_id,
            agent_id=agent_id
        )

        context['report'] = report_data
        context['filter_form'] = CommercialReportFilterForm(
            tenant=tenant,
            initial={
                'start_date': start_date,
                'end_date': end_date,
                'producer': producer_id,
                'agent': agent_id
            }
        )
        return context


class CommercialReportExportCSVView(TenantRequiredMixin, View):
    '''
    Exports commission settlements to CSV for payroll, bank transfers, or accounting.
    '''

    def get(self, request, *args, **kwargs):
        tenant = request.tenant
        settlements = CommissionSettlement.objects.filter(
            tenant=tenant
        ).select_related(
            'commission__policy__client',
            'commission__policy__insurer',
            'producer',
            'agent'
        ).order_by('-created_at')

        response = HttpResponse(content_type='text/csv; charset=utf-8')
        filename = f'repasses_{tenant.slug}_{timezone.now().strftime("%Y%m%d_%H%M")}.csv'
        response['Content-Disposition'] = f'attachment; filename="{filename}"'

        writer = csv.writer(response)
        # Header BOM for Excel UTF-8 compatibility
        response.write('\ufeff'.encode('utf8'))
        writer.writerow([
            'ID Repasse',
            'Apólice',
            'Cliente',
            'Seguradora',
            'Beneficiário',
            'Tipo',
            'Base de Cálculo (R$)',
            'Percentual (%)',
            'Valor do Repasse (R$)',
            'Status',
            'Data de Aprovação',
            'Data de Pagamento',
        ])

        for s in settlements:
            beneficiary = s.producer.name if s.producer else (s.agent.name if s.agent else 'N/A')
            b_type = 'Produtor' if s.producer else 'Agente'
            writer.writerow([
                s.pk,
                s.commission.policy.policy_number,
                s.commission.policy.client.name,
                s.commission.policy.insurer.name,
                beneficiary,
                b_type,
                str(s.basis_amount),
                str(s.percentage),
                str(s.settlement_amount),
                s.get_status_display(),
                s.approved_at.strftime('%d/%m/%Y %H:%M') if s.approved_at else '',
                s.paid_at.strftime('%d/%m/%Y %H:%M') if s.paid_at else '',
            ])

        return response
