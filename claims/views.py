'''
Views for Claims domain entities.
Implements Claim listing with search & filters, detail, create, update, delete.
Strictly tenant-scoped and RBAC-protected.
'''

from django.contrib import messages
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView

from claims.forms import ClaimForm
from claims.models import Claim, ClaimStatus
from insurance.models import Policy
from tenants.mixins import TenantScopedQuerySetMixin
from tenants.permissions import ManagerRequiredMixin, TenantRequiredMixin


class ClaimListView(TenantRequiredMixin, TenantScopedQuerySetMixin, ListView):
    '''
    List claims belonging to current tenant with text search and status/date/policy filters.
    '''
    model = Claim
    template_name = 'claims/claim_list.html'
    context_object_name = 'claims'
    paginate_by = 15

    def get_queryset(self):
        qs = super().get_queryset().select_related(
            'policy',
            'policy__client',
            'policy__insurer',
            'covered_item'
        )

        query = self.request.GET.get('q', '').strip()
        status = self.request.GET.get('status', '').strip()
        policy_id = self.request.GET.get('policy', '').strip()
        date_from = self.request.GET.get('date_from', '').strip()
        date_to = self.request.GET.get('date_to', '').strip()

        if query:
            qs = qs.filter(
                Q(claim_number__icontains=query) |
                Q(description__icontains=query) |
                Q(policy__policy_number__icontains=query) |
                Q(policy__client__name__icontains=query) |
                Q(covered_item__description__icontains=query)
            )
        if status:
            qs = qs.filter(status=status)
        if policy_id:
            qs = qs.filter(policy_id=policy_id)
        if date_from:
            qs = qs.filter(event_date__gte=date_from)
        if date_to:
            qs = qs.filter(event_date__lte=date_to)

        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['status_choices'] = ClaimStatus.choices
        context['current_status'] = self.request.GET.get('status', '')
        context['query'] = self.request.GET.get('q', '')
        context['current_policy_id'] = self.request.GET.get('policy', '')
        context['date_from'] = self.request.GET.get('date_from', '')
        context['date_to'] = self.request.GET.get('date_to', '')
        return context


class ClaimDetailView(TenantRequiredMixin, TenantScopedQuerySetMixin, DetailView):
    '''
    Detailed view of an individual claim, including linked policy, covered item, and financial details.
    '''
    model = Claim
    template_name = 'claims/claim_detail.html'
    context_object_name = 'claim'

    def get_queryset(self):
        return super().get_queryset().select_related(
            'policy',
            'policy__client',
            'policy__insurer',
            'policy__branch',
            'covered_item'
        )


class ClaimCreateView(TenantRequiredMixin, CreateView):
    '''
    Register a new insurance claim within the current tenant.
    '''
    model = Claim
    form_class = ClaimForm
    template_name = 'claims/claim_form.html'

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['tenant'] = self.request.tenant
        kwargs['policy_id'] = self.request.GET.get('policy')
        return kwargs

    def form_valid(self, form):
        form.instance.tenant = self.request.tenant
        messages.success(self.request, f'Sinistro #{form.instance.claim_number} registrado com sucesso!')
        return super().form_valid(form)

    def get_success_url(self):
        return reverse_lazy('claims:claim_detail', kwargs={'pk': self.object.pk})


class ClaimUpdateView(TenantRequiredMixin, TenantScopedQuerySetMixin, UpdateView):
    '''
    Update an existing insurance claim.
    '''
    model = Claim
    form_class = ClaimForm
    template_name = 'claims/claim_form.html'

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['tenant'] = self.request.tenant
        return kwargs

    def form_valid(self, form):
        messages.success(self.request, f'Sinistro #{form.instance.claim_number} atualizado com sucesso!')
        return super().form_valid(form)

    def get_success_url(self):
        return reverse_lazy('claims:claim_detail', kwargs={'pk': self.object.pk})


class ClaimDeleteView(ManagerRequiredMixin, TenantScopedQuerySetMixin, DeleteView):
    '''
    Delete a claim (manager or admin required).
    '''
    model = Claim
    template_name = 'claims/claim_confirm_delete.html'
    success_url = reverse_lazy('claims:claim_list')
    context_object_name = 'claim'

    def form_valid(self, form):
        claim_number = self.object.claim_number
        messages.success(self.request, f'Sinistro #{claim_number} removido com sucesso.')
        return super().form_valid(form)
