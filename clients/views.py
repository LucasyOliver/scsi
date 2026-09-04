'''
Views for Client management in SCSI.
Strictly tenant-scoped and RBAC-authorized.
'''

from django.contrib import messages
from django.db.models import Q
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView
from clients.forms import ClientForm
from clients.models import Client
from tenants.mixins import TenantScopedQuerySetMixin
from tenants.permissions import ManagerRequiredMixin, TenantRequiredMixin


class ClientListView(TenantRequiredMixin, TenantScopedQuerySetMixin, ListView):
    '''
    List of clients scoped to the active tenant, with search, filters, and pagination.
    '''
    model = Client
    template_name = 'clients/client_list.html'
    context_object_name = 'clients'
    paginate_by = 15

    def get_queryset(self):
        qs = super().get_queryset()
        query = self.request.GET.get('q', '').strip()
        person_type = self.request.GET.get('type', '').strip()
        status = self.request.GET.get('status', '').strip()

        if query:
            qs = qs.filter(
                Q(name__icontains=query) |
                Q(tax_id__icontains=query) |
                Q(email__icontains=query) |
                Q(phone__icontains=query) |
                Q(address_city__icontains=query)
            )

        if person_type in ['PF', 'PJ']:
            qs = qs.filter(person_type=person_type)

        if status == 'active':
            qs = qs.filter(is_active=True)
        elif status == 'inactive':
            qs = qs.filter(is_active=False)

        return qs.order_by('name')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['search_query'] = self.request.GET.get('q', '')
        context['selected_type'] = self.request.GET.get('type', '')
        context['selected_status'] = self.request.GET.get('status', '')
        return context


class ClientDetailView(TenantRequiredMixin, TenantScopedQuerySetMixin, DetailView):
    '''
    Detailed view of an individual client record.
    '''
    model = Client
    template_name = 'clients/client_detail.html'
    context_object_name = 'client'


class ClientCreateView(TenantRequiredMixin, CreateView):
    '''
    Create a new client within the active tenant.
    '''
    model = Client
    form_class = ClientForm
    template_name = 'clients/client_form.html'
    success_url = reverse_lazy('clients:client_list')

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['tenant'] = self.request.tenant
        return kwargs

    def form_valid(self, form):
        form.instance.tenant = self.request.tenant
        messages.success(self.request, f'Cliente "{form.instance.name}" cadastrado com sucesso!')
        return super().form_valid(form)


class ClientUpdateView(TenantRequiredMixin, TenantScopedQuerySetMixin, UpdateView):
    '''
    Update an existing client record.
    '''
    model = Client
    form_class = ClientForm
    template_name = 'clients/client_form.html'

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['tenant'] = self.request.tenant
        return kwargs

    def get_success_url(self):
        return reverse_lazy('clients:client_detail', kwargs={'pk': self.object.pk})

    def form_valid(self, form):
        messages.success(self.request, f'Dados do cliente "{form.instance.name}" atualizados com sucesso.')
        return super().form_valid(form)


class ClientDeleteView(ManagerRequiredMixin, TenantScopedQuerySetMixin, DeleteView):
    '''
    Delete or deactivate a client record.
    Restricted to Manager and Owner.
    '''
    model = Client
    template_name = 'clients/client_confirm_delete.html'
    success_url = reverse_lazy('clients:client_list')
    context_object_name = 'client'

    def form_valid(self, form):
        client_name = self.object.name
        messages.success(self.request, f'Cliente "{client_name}" removido com sucesso.')
        return super().form_valid(form)
