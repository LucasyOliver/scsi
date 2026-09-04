'''
Views for Insurance domain entities (Sprint 3: InsuranceBranch).
Strictly tenant-scoped and RBAC-authorized.
'''

from django.contrib import messages
from django.db.models import Q
from django.urls import reverse_lazy
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView
from insurance.forms import InsuranceBranchForm
from insurance.models import InsuranceBranch
from tenants.mixins import TenantScopedQuerySetMixin
from tenants.permissions import AdminRequiredMixin, ManagerRequiredMixin, TenantRequiredMixin


class InsuranceBranchListView(TenantRequiredMixin, TenantScopedQuerySetMixin, ListView):
    '''
    List of insurance branches configured in the active tenant.
    '''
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
    '''
    Detailed view of an insurance branch.
    '''
    model = InsuranceBranch
    template_name = 'insurance/branch_detail.html'
    context_object_name = 'branch'


class InsuranceBranchCreateView(AdminRequiredMixin, CreateView):
    '''
    Create a new insurance branch within the active tenant.
    '''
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
        messages.success(self.request, f'Ramo de seguro "{form.instance.name}" criado com sucesso!')
        return super().form_valid(form)


class InsuranceBranchUpdateView(AdminRequiredMixin, TenantScopedQuerySetMixin, UpdateView):
    '''
    Update an existing insurance branch.
    '''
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
    '''
    Delete an insurance branch.
    '''
    model = InsuranceBranch
    template_name = 'insurance/branch_confirm_delete.html'
    success_url = reverse_lazy('insurance:branch_list')
    context_object_name = 'branch'

    def form_valid(self, form):
        name = self.object.name
        messages.success(self.request, f'Ramo "{name}" removido com sucesso.')
        return super().form_valid(form)
