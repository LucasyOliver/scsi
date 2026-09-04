'''
Views for CRM domain entities (Kanban, Grid, Negotiations, Pipelines, Stages, and Drag & Drop).
Strictly tenant-scoped and RBAC-protected.
'''

import json
from decimal import Decimal
from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_protect
from django.views.generic import CreateView, DeleteView, DetailView, ListView, TemplateView, UpdateView

from crm.forms import NegotiationForm, PipelineForm, PipelineStageForm
from crm.models import Negotiation, NegotiationMovement, NegotiationStatus, Pipeline, PipelineStage
from crm.services import CRMService
from tenants.mixins import TenantScopedQuerySetMixin
from tenants.permissions import AdminRequiredMixin, ManagerRequiredMixin, TenantRequiredMixin


# ==============================================================================
# Kanban and Grid Views (RF-15, Sprint 6)
# ==============================================================================

class CRMKanbanView(TenantRequiredMixin, TemplateView):
    '''
    Visual Kanban Board view for the CRM pipeline.
    Renders stages as columns and negotiations as draggable cards.
    Calculates stage sums and funnel metrics.
    '''
    template_name = 'crm/kanban.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        tenant = self.request.tenant

        # 1. Resolve active pipeline
        pipelines = Pipeline.objects.filter(tenant=tenant, is_active=True).order_by('-is_default', 'name')
        active_pipeline_id = self.request.GET.get('pipeline')
        if active_pipeline_id:
            active_pipeline = pipelines.filter(pk=active_pipeline_id).first()
        else:
            active_pipeline = pipelines.filter(is_default=True).first() or pipelines.first()

        # If tenant has no pipelines, create a default one with standard insurance stages
        if not active_pipeline:
            active_pipeline = Pipeline.objects.create(
                tenant=tenant,
                name='Funil de Vendas Padrão',
                is_default=True
            )
            standard_stages = [
                ('Prospecção / Lead', 1, '#2563EB', False),
                ('Qualificação', 2, '#4F46E5', False),
                ('Cotação / Proposta', 3, '#D97706', False),
                ('Negociação / Fechamento', 4, '#7C3AED', False),
                ('Ganha / Emitida', 5, '#166534', True),
                ('Perdida', 6, '#D64545', True),
            ]
            for name, order, color, is_closed in standard_stages:
                PipelineStage.objects.create(
                    pipeline=active_pipeline,
                    name=name,
                    order=order,
                    color=color,
                    is_closed=is_closed
                )
            pipelines = Pipeline.objects.filter(tenant=tenant, is_active=True)

        context['pipelines'] = pipelines
        context['active_pipeline'] = active_pipeline

        if active_pipeline:
            stages = list(active_pipeline.stages.filter(is_active=True).order_by('order', 'id'))
            context['stages'] = stages

            # Base queryset for negotiations
            negs_qs = Negotiation.objects.filter(
                tenant=tenant,
                pipeline=active_pipeline
            ).select_related('client', 'producer', 'stage')

            # User-specific scoping for PRODUCER / AGENT roles
            membership = getattr(self.request, 'tenant_membership', None)
            if membership and membership.is_producer_or_agent and not self.request.user.is_superuser:
                negs_qs = negs_qs.filter(producer=self.request.user)

            # Filters
            query = self.request.GET.get('q', '').strip()
            producer_id = self.request.GET.get('producer', '').strip()
            status = self.request.GET.get('status', '').strip()

            if query:
                negs_qs = negs_qs.filter(
                    Q(title__icontains=query) |
                    Q(client__name__icontains=query) |
                    Q(notes__icontains=query)
                )
            if producer_id:
                negs_qs = negs_qs.filter(producer_id=producer_id)
            if status:
                negs_qs = negs_qs.filter(status=status)

            # Group negotiations by stage
            all_negs = list(negs_qs)
            for stage in stages:
                stage_negs = [neg for neg in all_negs if neg.stage_id == stage.id]
                stage.negotiations_list = stage_negs
                stage.total_value_sum = sum((neg.value_amount for neg in stage_negs), Decimal('0.00'))

            # Funnel metrics
            context['funnel_metrics'] = CRMService.get_funnel_metrics(
                active_pipeline,
                tenant,
                user_filter=self.request.user if (membership and membership.is_producer_or_agent and not self.request.user.is_superuser) else None
            )

        context['query'] = self.request.GET.get('q', '')
        context['current_producer_id'] = self.request.GET.get('producer', '')
        context['current_status'] = self.request.GET.get('status', '')
        context['status_choices'] = NegotiationStatus.choices
        return context


class CRMGridView(TenantRequiredMixin, TenantScopedQuerySetMixin, ListView):
    '''
    Tabular Grid view of all negotiations within the active tenant and filters.
    '''
    model = Negotiation
    template_name = 'crm/grid.html'
    context_object_name = 'negotiations'
    paginate_by = 15

    def get_queryset(self):
        qs = super().get_queryset().select_related('client', 'pipeline', 'stage', 'producer')

        # Scope for producers
        membership = getattr(self.request, 'tenant_membership', None)
        if membership and membership.is_producer_or_agent and not self.request.user.is_superuser:
            qs = qs.filter(producer=self.request.user)

        query = self.request.GET.get('q', '').strip()
        pipeline_id = self.request.GET.get('pipeline', '').strip()
        stage_id = self.request.GET.get('stage', '').strip()
        status = self.request.GET.get('status', '').strip()
        producer_id = self.request.GET.get('producer', '').strip()

        if query:
            qs = qs.filter(
                Q(title__icontains=query) |
                Q(client__name__icontains=query) |
                Q(notes__icontains=query)
            )
        if pipeline_id:
            qs = qs.filter(pipeline_id=pipeline_id)
        if stage_id:
            qs = qs.filter(stage_id=stage_id)
        if status:
            qs = qs.filter(status=status)
        if producer_id:
            qs = qs.filter(producer_id=producer_id)

        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        tenant = self.request.tenant
        context['pipelines'] = Pipeline.objects.filter(tenant=tenant, is_active=True)
        context['stages'] = PipelineStage.objects.filter(pipeline__tenant=tenant, is_active=True).order_by('pipeline', 'order')
        context['status_choices'] = NegotiationStatus.choices
        context['query'] = self.request.GET.get('q', '')
        context['current_pipeline_id'] = self.request.GET.get('pipeline', '')
        context['current_stage_id'] = self.request.GET.get('stage', '')
        context['current_status'] = self.request.GET.get('status', '')
        context['current_producer_id'] = self.request.GET.get('producer', '')
        return context


# ==============================================================================
# Negotiation CRUD Views (Sprint 6)
# ==============================================================================

class NegotiationDetailView(TenantRequiredMixin, TenantScopedQuerySetMixin, DetailView):
    '''
    Detailed view of a negotiation, including audit history of stage movements.
    '''
    model = Negotiation
    template_name = 'crm/negotiation_detail.html'
    context_object_name = 'negotiation'

    def get_queryset(self):
        return super().get_queryset().select_related('client', 'pipeline', 'stage', 'producer')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['movements'] = self.object.movements.select_related(
            'from_stage', 'to_stage', 'moved_by'
        ).order_by('-moved_at')
        return context


class NegotiationCreateView(TenantRequiredMixin, CreateView):
    '''
    Create a new commercial negotiation opportunity in the CRM.
    '''
    model = Negotiation
    form_class = NegotiationForm
    template_name = 'crm/negotiation_form.html'

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['tenant'] = self.request.tenant
        kwargs['pipeline_id'] = self.request.GET.get('pipeline')
        return kwargs

    def form_valid(self, form):
        form.instance.tenant = self.request.tenant
        if not form.instance.producer and self.request.user.is_authenticated:
            form.instance.producer = self.request.user

        response = super().form_valid(form)

        # Record initial movement
        NegotiationMovement.objects.create(
            tenant=self.request.tenant,
            negotiation=self.object,
            from_stage=None,
            to_stage=self.object.stage,
            moved_by=self.request.user,
            moved_at=self.object.created_at
        )

        messages.success(self.request, f'Oportunidade "{self.object.title}" criada com sucesso no CRM!')
        return response

    def get_success_url(self):
        return reverse_lazy('crm:negotiation_detail', kwargs={'pk': self.object.pk})


class NegotiationUpdateView(TenantRequiredMixin, TenantScopedQuerySetMixin, UpdateView):
    '''
    Update an existing negotiation.
    '''
    model = Negotiation
    form_class = NegotiationForm
    template_name = 'crm/negotiation_form.html'

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['tenant'] = self.request.tenant
        return kwargs

    def form_valid(self, form):
        old_stage = self.get_object().stage
        response = super().form_valid(form)
        new_stage = self.object.stage

        if old_stage.id != new_stage.id:
            NegotiationMovement.objects.create(
                tenant=self.request.tenant,
                negotiation=self.object,
                from_stage=old_stage,
                to_stage=new_stage,
                moved_by=self.request.user
            )

        messages.success(self.request, f'Negociação "{self.object.title}" atualizada com sucesso.')
        return response

    def get_success_url(self):
        return reverse_lazy('crm:negotiation_detail', kwargs={'pk': self.object.pk})


class NegotiationDeleteView(ManagerRequiredMixin, TenantScopedQuerySetMixin, DeleteView):
    '''
    Delete a negotiation (manager or admin required).
    '''
    model = Negotiation
    template_name = 'crm/negotiation_confirm_delete.html'
    success_url = reverse_lazy('crm:kanban')
    context_object_name = 'negotiation'

    def form_valid(self, form):
        title = self.object.title
        messages.success(self.request, f'Negociação "{title}" removida com sucesso.')
        return super().form_valid(form)


# ==============================================================================
# Drag & Drop Movement Endpoint (UC-04, Sprint 6)
# ==============================================================================

@method_decorator(csrf_protect, name='dispatch')
class NegotiationMoveView(TenantRequiredMixin, View):
    '''
    Handles drag & drop stage movement via AJAX/POST.
    Enforces authorization and returns JSON with updated negotiation state.
    '''

    def post(self, request, pk, *args, **kwargs):
        tenant = request.tenant

        # Parse target stage_id from either form-data or JSON body
        to_stage_id = request.POST.get('stage_id')
        if not to_stage_id and request.body:
            try:
                data = json.loads(request.body)
                to_stage_id = data.get('stage_id')
            except json.JSONDecodeError:
                pass

        if not to_stage_id:
            return JsonResponse({'error': 'stage_id obrigatório.'}, status=400)

        try:
            negotiation, movement = CRMService.move_negotiation(
                negotiation_id=pk,
                to_stage_id=to_stage_id,
                user=request.user,
                tenant=tenant
            )
            return JsonResponse({
                'success': True,
                'negotiation_id': negotiation.pk,
                'new_stage_id': negotiation.stage_id,
                'new_stage_name': negotiation.stage.name,
                'status': negotiation.status,
                'status_display': negotiation.get_status_display(),
            })
        except PermissionDenied as e:
            return JsonResponse({'error': str(e)}, status=403)
        except ValidationError as e:
            return JsonResponse({'error': e.messages[0] if hasattr(e, 'messages') else str(e)}, status=400)
        except Exception as e:
            return JsonResponse({'error': f'Falha ao mover negociação: {str(e)}'}, status=500)


# ==============================================================================
# Pipeline & Stage Configuration Views (Sprint 6)
# ==============================================================================

class PipelineListView(AdminRequiredMixin, TenantScopedQuerySetMixin, ListView):
    '''
    List and configure sales pipelines.
    '''
    model = Pipeline
    template_name = 'crm/pipeline_list.html'
    context_object_name = 'pipelines'


class PipelineCreateView(AdminRequiredMixin, CreateView):
    '''
    Create a new sales pipeline.
    '''
    model = Pipeline
    form_class = PipelineForm
    template_name = 'crm/pipeline_form.html'
    success_url = reverse_lazy('crm:pipeline_list')

    def form_valid(self, form):
        form.instance.tenant = self.request.tenant
        messages.success(self.request, f'Pipeline "{form.instance.name}" criado com sucesso!')
        return super().form_valid(form)


class PipelineUpdateView(AdminRequiredMixin, TenantScopedQuerySetMixin, UpdateView):
    '''
    Update pipeline configuration and order of stages.
    '''
    model = Pipeline
    form_class = PipelineForm
    template_name = 'crm/pipeline_form.html'
    success_url = reverse_lazy('crm:pipeline_list')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['stages'] = self.object.stages.all().order_by('order', 'id')
        return context

    def form_valid(self, form):
        messages.success(self.request, f'Pipeline "{form.instance.name}" atualizado com sucesso!')
        return super().form_valid(form)


class PipelineStageCreateView(AdminRequiredMixin, CreateView):
    '''
    Add a new stage to a pipeline.
    '''
    model = PipelineStage
    form_class = PipelineStageForm
    template_name = 'crm/stage_form.html'

    def dispatch(self, request, *args, **kwargs):
        self.pipeline = get_object_or_404(Pipeline, pk=self.kwargs['pipeline_pk'], tenant=request.tenant)
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['pipeline'] = self.pipeline
        return context

    def form_valid(self, form):
        form.instance.pipeline = self.pipeline
        messages.success(self.request, f'Etapa "{form.instance.name}" adicionada ao pipeline!')
        return super().form_valid(form)

    def get_success_url(self):
        return reverse_lazy('crm:pipeline_update', kwargs={'pk': self.pipeline.pk})


class PipelineStageUpdateView(AdminRequiredMixin, UpdateView):
    '''
    Update an existing stage.
    '''
    model = PipelineStage
    form_class = PipelineStageForm
    template_name = 'crm/stage_form.html'

    def get_queryset(self):
        return PipelineStage.objects.filter(pipeline__tenant=self.request.tenant)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['pipeline'] = self.object.pipeline
        return context

    def form_valid(self, form):
        messages.success(self.request, f'Etapa "{form.instance.name}" atualizada com sucesso!')
        return super().form_valid(form)

    def get_success_url(self):
        return reverse_lazy('crm:pipeline_update', kwargs={'pk': self.object.pipeline.pk})


class StageReorderView(AdminRequiredMixin, View):
    '''
    Reorder stages within a pipeline (Sprint 6).
    Receives stage_id and direction ('up' or 'down') or a sequence list.
    '''

    def post(self, request, pk, *args, **kwargs):
        stage = get_object_or_404(PipelineStage, pk=pk, pipeline__tenant=request.tenant)
        direction = request.POST.get('direction')
        pipeline = stage.pipeline

        stages = list(pipeline.stages.all().order_by('order', 'id'))
        idx = stages.index(stage)

        if direction == 'up' and idx > 0:
            other = stages[idx - 1]
            stage.order, other.order = other.order, stage.order
            stage.save()
            other.save()
            messages.success(request, f'Etapa "{stage.name}" movida para cima.')
        elif direction == 'down' and idx < len(stages) - 1:
            other = stages[idx + 1]
            stage.order, other.order = other.order, stage.order
            stage.save()
            other.save()
            messages.success(request, f'Etapa "{stage.name}" movida para baixo.')

        return redirect('crm:pipeline_update', pk=pipeline.pk)
