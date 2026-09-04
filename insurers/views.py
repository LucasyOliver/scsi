'''
Views for Insurer partner management in SCSI.
Strictly tenant-scoped and RBAC-authorized.
'''

from django.contrib import messages
from django.db.models import Q
from django.urls import reverse_lazy
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView
from insurers.forms import InsurerForm
from insurers.models import Insurer
from tenants.mixins import TenantScopedQuerySetMixin
from tenants.permissions import AdminRequiredMixin, ManagerRequiredMixin, TenantRequiredMixin


class InsurerListView(TenantRequiredMixin, TenantScopedQuerySetMixin, ListView):
    '''
    List of insurance companies partner of the active tenant.
    '''
    model = Insurer
    template_name = 'insurers/insurer_list.html'
    context_object_name = 'insurers'
    paginate_by = 15

    def get_queryset(self):
        qs = super().get_queryset()
        query = self.request.GET.get('q', '').strip()
        status = self.request.GET.get('status', '').strip()

        if query:
            qs = qs.filter(
                Q(name__icontains=query) |
                Q(legal_name__icontains=query) |
                Q(tax_id__icontains=query) |
                Q(code__icontains=query)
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


class InsurerDetailView(TenantRequiredMixin, TenantScopedQuerySetMixin, DetailView):
    '''
    Detailed view of an insurer record.
    '''
    model = Insurer
    template_name = 'insurers/insurer_detail.html'
    context_object_name = 'insurer'


class InsurerCreateView(AdminRequiredMixin, CreateView):
    '''
    Create a new insurer record within the active tenant.
    '''
    model = Insurer
    form_class = InsurerForm
    template_name = 'insurers/insurer_form.html'
    success_url = reverse_lazy('insurers:insurer_list')

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['tenant'] = self.request.tenant
        return kwargs

    def form_valid(self, form):
        form.instance.tenant = self.request.tenant
        messages.success(self.request, f'Seguradora "{form.instance.name}" cadastrada com sucesso!')
        return super().form_valid(form)


class InsurerUpdateView(AdminRequiredMixin, TenantScopedQuerySetMixin, UpdateView):
    '''
    Update an existing insurer record.
    '''
    model = Insurer
    form_class = InsurerForm
    template_name = 'insurers/insurer_form.html'

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['tenant'] = self.request.tenant
        return kwargs

    def get_success_url(self):
        return reverse_lazy('insurers:insurer_detail', kwargs={'pk': self.object.pk})

    def form_valid(self, form):
        messages.success(self.request, f'Seguradora "{form.instance.name}" atualizada com sucesso.')
        return super().form_valid(form)


class InsurerDeleteView(ManagerRequiredMixin, TenantScopedQuerySetMixin, DeleteView):
    '''
    Delete an insurer record.
    '''
    model = Insurer
    template_name = 'insurers/insurer_confirm_delete.html'
    success_url = reverse_lazy('insurers:insurer_list')
    context_object_name = 'insurer'

    def form_valid(self, form):
        name = self.object.name
        messages.success(self.request, f'Seguradora "{name}" removida com sucesso.')
        return super().form_valid(form)
