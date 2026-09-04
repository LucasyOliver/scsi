'''
Views for Insurance domain entities (Branches, Proposals, Policies, Items, Coverages).
Implements the "Gerar apólice" action and conversion workflow (RF-10, UC-02).
Strictly tenant-scoped and RBAC-authorized.
'''

from decimal import Decimal
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils import timezone
from django.views import View
from django.views.generic import CreateView, DeleteView, DetailView, FormView, ListView, UpdateView
from insurance.forms import (
    CoverageForm,
    CoveredItemForm,
    InsuranceBranchForm,
    PolicyForm,
    ProposalConvertForm,
    ProposalForm,
)
from insurance.models import (
    Coverage,
    CoveredItem,
    InsuranceBranch,
    Policy,
    PolicyStatus,
    Proposal,
    ProposalStatus,
)
from insurance.services import ProposalConversionService
from tenants.mixins import TenantScopedQuerySetMixin
from tenants.permissions import AdminRequiredMixin, ManagerRequiredMixin, TenantRequiredMixin


# ==============================================================================
# Insurance Branches Views
# ==============================================================================

class InsuranceBranchListView(TenantRequiredMixin, TenantScopedQuerySetMixin, ListView):
    model = InsuranceBranch
    template_name = 'insurance/branch_list.html'
    context_object_name = 'branches'
    paginate_by = 15

    def get_queryset(self):
        qs = super().get_queryset()
        query = self.request.GET.get('q', '').strip()
        status = self.request.GET.get('status', '').strip()

        if query:
            qs = qs.filter(
                Q(name__icontains=query) |
                Q(code__icontains=query) |
                Q(description__icontains=query)
            )
        if status == 'active':
            qs = qs.filter(is_active=True)
        elif status == 'inactive':
            qs = qs.filter(is_active=False)

        return qs.order_by('name')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['search_query'] = self.request.GET.get('q', '')
        context['selected_status'] = self.request.GET.get('status', '')
        return context


class InsuranceBranchDetailView(TenantRequiredMixin, TenantScopedQuerySetMixin, DetailView):
    model = InsuranceBranch
    template_name = 'insurance/branch_detail.html'
    context_object_name = 'branch'


class InsuranceBranchCreateView(AdminRequiredMixin, CreateView):
    model = InsuranceBranch
    form_class = InsuranceBranchForm
    template_name = 'insurance/branch_form.html'
    success_url = reverse_lazy('insurance:branch_list')

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['tenant'] = self.request.tenant
        return kwargs

    def form_valid(self, form):
        form.instance.tenant = self.request.tenant
        messages.success(self.request, f'Ramo de seguro "{form.instance.name}" cadastrado com sucesso!')
        return super().form_valid(form)


class InsuranceBranchUpdateView(AdminRequiredMixin, TenantScopedQuerySetMixin, UpdateView):
    model = InsuranceBranch
    form_class = InsuranceBranchForm
    template_name = 'insurance/branch_form.html'

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['tenant'] = self.request.tenant
        return kwargs

    def get_success_url(self):
        return reverse_lazy('insurance:branch_detail', kwargs={'pk': self.object.pk})

    def form_valid(self, form):
        messages.success(self.request, f'Ramo "{form.instance.name}" atualizado com sucesso.')
        return super().form_valid(form)


class InsuranceBranchDeleteView(ManagerRequiredMixin, TenantScopedQuerySetMixin, DeleteView):
    model = InsuranceBranch
    template_name = 'insurance/branch_confirm_delete.html'
    success_url = reverse_lazy('insurance:branch_list')
    context_object_name = 'branch'

    def form_valid(self, form):
        name = self.object.name
        messages.success(self.request, f'Ramo "{name}" removido com sucesso.')
        return super().form_valid(form)


# ==============================================================================
# Proposals Views
# ==============================================================================

class ProposalListView(TenantRequiredMixin, TenantScopedQuerySetMixin, ListView):
    '''
    List of commercial insurance proposals scoped to active tenant.
    '''
    model = Proposal
    template_name = 'insurance/proposal_list.html'
    context_object_name = 'proposals'
    paginate_by = 15

    def get_queryset(self):
        qs = super().get_queryset().select_related('client', 'insurer', 'branch')
        query = self.request.GET.get('q', '').strip()
        status = self.request.GET.get('status', '').strip()

        if query:
            qs = qs.filter(
                Q(number__icontains=query) |
                Q(client__name__icontains=query) |
                Q(client__tax_id__icontains=query) |
                Q(insurer__name__icontains=query) |
                Q(branch__name__icontains=query)
            )
        if status:
            qs = qs.filter(status=status)

        return qs.order_by('-issued_at', '-created_at')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['search_query'] = self.request.GET.get('q', '')
        context['selected_status'] = self.request.GET.get('status', '')
        context['statuses'] = ProposalStatus.choices
        return context


class ProposalDetailView(TenantRequiredMixin, TenantScopedQuerySetMixin, DetailView):
    '''
    Proposal detail view with covered items, coverages, and conversion status.
    '''
    model = Proposal
    template_name = 'insurance/proposal_detail.html'
    context_object_name = 'proposal'

    def get_queryset(self):
        return super().get_queryset().select_related('client', 'insurer', 'branch', 'converted_policy')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        proposal = self.object
        context['covered_items'] = proposal.covered_items.prefetch_related('coverages').all()
        context['convert_form'] = ProposalConvertForm(initial={
            'start_date': proposal.issued_at,
            'end_date': proposal.issued_at.replace(year=proposal.issued_at.year + 1),
            'commission_amount': (proposal.premium_amount * Decimal('0.15')).quantize(Decimal('0.01')),
        })
        context['conversion_logs'] = proposal.conversion_logs.select_related('performed_by', 'policy').all()
        return context


class ProposalCreateView(TenantRequiredMixin, CreateView):
    '''
    Create a new proposal in active tenant.
    '''
    model = Proposal
    form_class = ProposalForm
    template_name = 'insurance/proposal_form.html'
    success_url = reverse_lazy('insurance:proposal_list')

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['tenant'] = self.request.tenant
        return kwargs

    def form_valid(self, form):
        form.instance.tenant = self.request.tenant
        messages.success(self.request, f'Proposta #{form.instance.number} criada com sucesso!')
        return super().form_valid(form)


class ProposalUpdateView(TenantRequiredMixin, TenantScopedQuerySetMixin, UpdateView):
    '''
    Update proposal details.
    '''
    model = Proposal
    form_class = ProposalForm
    template_name = 'insurance/proposal_form.html'

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['tenant'] = self.request.tenant
        return kwargs

    def get_success_url(self):
        return reverse_lazy('insurance:proposal_detail', kwargs={'pk': self.object.pk})

    def form_valid(self, form):
        messages.success(self.request, f'Proposta #{form.instance.number} atualizada com sucesso.')
        return super().form_valid(form)


class ProposalDeleteView(ManagerRequiredMixin, TenantScopedQuerySetMixin, DeleteView):
    '''
    Delete proposal.
    '''
    model = Proposal
    template_name = 'insurance/proposal_confirm_delete.html'
    success_url = reverse_lazy('insurance:proposal_list')
    context_object_name = 'proposal'

    def form_valid(self, form):
        num = self.object.number
        messages.success(self.request, f'Proposta #{num} removida com sucesso.')
        return super().form_valid(form)


class ProposalConvertView(TenantRequiredMixin, View):
    '''
    Triggers the atomic, idempotent conversion of a Proposal into a Policy (RF-10, UC-02).
    '''

    def post(self, request, pk, *args, **kwargs):
        proposal = get_object_or_404(Proposal, pk=pk, tenant=request.tenant)
        form = ProposalConvertForm(request.POST)

        if not form.is_valid():
            messages.error(request, 'Dados de vigência ou formulário inválidos para conversão.')
            return redirect('insurance:proposal_detail', pk=proposal.pk)

        policy_number = form.cleaned_data.get('policy_number')
        start_date = form.cleaned_data.get('start_date')
        end_date = form.cleaned_data.get('end_date')
        commission_amount = form.cleaned_data.get('commission_amount')
        idempotency_key = form.cleaned_data.get('idempotency_key')

        try:
            policy, created = ProposalConversionService.convert_proposal_to_policy(
                proposal_id=proposal.pk,
                tenant=request.tenant,
                user=request.user,
                policy_number=policy_number,
                start_date=start_date,
                end_date=end_date,
                commission_amount=commission_amount,
                idempotency_key=idempotency_key,
            )

            if created:
                messages.success(
                    request,
                    f'Sucesso! A proposta #{proposal.number} foi convertida na apólice #{policy.policy_number}.'
                )
            else:
                messages.info(
                    request,
                    f'Esta proposta já havia sido convertida previamente na apólice #{policy.policy_number} (operação idempotente).'
                )

            return redirect('insurance:policy_detail', pk=policy.pk)

        except ValidationError as e:
            messages.error(request, str(e))
            return redirect('insurance:proposal_detail', pk=proposal.pk)


# ==============================================================================
# Policies Views
# ==============================================================================

class PolicyListView(TenantRequiredMixin, TenantScopedQuerySetMixin, ListView):
    '''
    List of policies scoped to active tenant.
    '''
    model = Policy
    template_name = 'insurance/policy_list.html'
    context_object_name = 'policies'
    paginate_by = 15

    def get_queryset(self):
        qs = super().get_queryset().select_related('client', 'insurer', 'branch', 'source_proposal')
        query = self.request.GET.get('q', '').strip()
        status = self.request.GET.get('status', '').strip()

        if query:
            qs = qs.filter(
                Q(policy_number__icontains=query) |
                Q(client__name__icontains=query) |
                Q(client__tax_id__icontains=query) |
                Q(insurer__name__icontains=query) |
                Q(branch__name__icontains=query)
            )
        if status:
            qs = qs.filter(status=status)

        return qs.order_by('-start_date', '-created_at')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['search_query'] = self.request.GET.get('q', '')
        context['selected_status'] = self.request.GET.get('status', '')
        context['statuses'] = PolicyStatus.choices
        return context


class PolicyDetailView(TenantRequiredMixin, TenantScopedQuerySetMixin, DetailView):
    '''
    Detailed view of a policy, including covered items, coverages, and audit info.
    '''
    model = Policy
    template_name = 'insurance/policy_detail.html'
    context_object_name = 'policy'

    def get_queryset(self):
        return super().get_queryset().select_related('client', 'insurer', 'branch', 'source_proposal')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        policy = self.object
        context['covered_items'] = policy.covered_items.prefetch_related('coverages').all()
        return context


class PolicyCreateView(TenantRequiredMixin, CreateView):
    '''
    Create a direct policy in active tenant.
    '''
    model = Policy
    form_class = PolicyForm
    template_name = 'insurance/policy_form.html'
    success_url = reverse_lazy('insurance:policy_list')

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['tenant'] = self.request.tenant
        return kwargs

    def form_valid(self, form):
        form.instance.tenant = self.request.tenant
        messages.success(self.request, f'Apólice #{form.instance.policy_number} cadastrada com sucesso!')
        return super().form_valid(form)


class PolicyUpdateView(TenantRequiredMixin, TenantScopedQuerySetMixin, UpdateView):
    '''
    Update an existing policy.
    '''
    model = Policy
    form_class = PolicyForm
    template_name = 'insurance/policy_form.html'

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['tenant'] = self.request.tenant
        return kwargs

    def get_success_url(self):
        return reverse_lazy('insurance:policy_detail', kwargs={'pk': self.object.pk})

    def form_valid(self, form):
        messages.success(self.request, f'Apólice #{form.instance.policy_number} atualizada com sucesso.')
        return super().form_valid(form)


class PolicyDeleteView(ManagerRequiredMixin, TenantScopedQuerySetMixin, DeleteView):
    '''
    Delete a policy.
    '''
    model = Policy
    template_name = 'insurance/policy_confirm_delete.html'
    success_url = reverse_lazy('insurance:policy_list')
    context_object_name = 'policy'

    def form_valid(self, form):
        num = self.object.policy_number
        messages.success(self.request, f'Apólice #{num} removida com sucesso.')
        return super().form_valid(form)


# ==============================================================================
# Covered Items & Coverages Views
# ==============================================================================

class ProposalItemCreateView(TenantRequiredMixin, CreateView):
    '''
    Add an insurable covered item to a proposal.
    '''
    model = CoveredItem
    form_class = CoveredItemForm
    template_name = 'insurance/item_form.html'

    def dispatch(self, request, *args, **kwargs):
        self.proposal = get_object_or_404(Proposal, pk=self.kwargs['proposal_pk'], tenant=request.tenant)
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['parent_object'] = self.proposal
        context['parent_type'] = 'proposta'
        return context

    def form_valid(self, form):
        form.instance.tenant = self.request.tenant
        form.instance.proposal = self.proposal
        messages.success(self.request, f'Item "{form.instance.description}" adicionado à proposta.')
        return super().form_valid(form)

    def get_success_url(self):
        return reverse_lazy('insurance:proposal_detail', kwargs={'pk': self.proposal.pk})


class PolicyItemCreateView(TenantRequiredMixin, CreateView):
    '''
    Add an insurable covered item directly to a policy.
    '''
    model = CoveredItem
    form_class = CoveredItemForm
    template_name = 'insurance/item_form.html'

    def dispatch(self, request, *args, **kwargs):
        self.policy = get_object_or_404(Policy, pk=self.kwargs['policy_pk'], tenant=request.tenant)
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['parent_object'] = self.policy
        context['parent_type'] = 'apólice'
        return context

    def form_valid(self, form):
        form.instance.tenant = self.request.tenant
        form.instance.policy = self.policy
        messages.success(self.request, f'Item "{form.instance.description}" adicionado à apólice.')
        return super().form_valid(form)

    def get_success_url(self):
        return reverse_lazy('insurance:policy_detail', kwargs={'pk': self.policy.pk})


class ItemCoverageCreateView(TenantRequiredMixin, CreateView):
    '''
    Add a coverage line to a CoveredItem.
    '''
    model = Coverage
    form_class = CoverageForm
    template_name = 'insurance/coverage_form.html'

    def dispatch(self, request, *args, **kwargs):
        self.item = get_object_or_404(CoveredItem, pk=self.kwargs['item_pk'], tenant=request.tenant)
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['covered_item'] = self.item
        return context

    def form_valid(self, form):
        form.instance.tenant = self.request.tenant
        form.instance.covered_item = self.item
        messages.success(self.request, f'Cobertura "{form.instance.name}" cadastrada.')
        return super().form_valid(form)

    def get_success_url(self):
        if self.item.proposal:
            return reverse_lazy('insurance:proposal_detail', kwargs={'pk': self.item.proposal.pk})
        elif self.item.policy:
            return reverse_lazy('insurance:policy_detail', kwargs={'pk': self.item.policy.pk})
        return reverse_lazy('insurance:proposal_list')


class CoveredItemDeleteView(ManagerRequiredMixin, TenantScopedQuerySetMixin, DeleteView):
    '''
    Remove an item.
    '''
    model = CoveredItem
    template_name = 'insurance/item_confirm_delete.html'
    context_object_name = 'item'

    def get_success_url(self):
        if self.object.proposal:
            return reverse_lazy('insurance:proposal_detail', kwargs={'pk': self.object.proposal.pk})
        elif self.object.policy:
            return reverse_lazy('insurance:policy_detail', kwargs={'pk': self.object.policy.pk})
        return reverse_lazy('insurance:proposal_list')
