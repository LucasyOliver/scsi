'''
Views for AI summary requests, real-time status polling, and card rendering.
Follows PRD Sections 19.26, 21.2, 24.2, and RF-24.
'''

import logging
from django.contrib import messages
from django.contrib.contenttypes.models import ContentType
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View

from ai.models import AISummary, SummaryStatus
from ai.services.summary_service import AISummaryService
from tenants.permissions import TenantRequiredMixin

logger = logging.getLogger(__name__)


class RequestSummaryView(TenantRequiredMixin, View):
    '''
    Endpoint to trigger generation of an AI summary for any supported entity (RF-24).
    Accepts POST with content_type, object_id, and optional force_refresh.
    '''

    def post(self, request, *args, **kwargs):
        content_type_model = request.POST.get('content_type', '').strip()
        object_id_raw = request.POST.get('object_id', '').strip()
        force_refresh = request.POST.get('force_refresh') in {'1', 'true', 'True'}

        if not content_type_model or not object_id_raw:
            if request.headers.get('x-requested-with') == 'XMLHttpRequest' or 'application/json' in request.headers.get('Accept', ''):
                return JsonResponse({'status': 'error', 'message': 'Parâmetros obrigatórios ausentes.'}, status=400)
            messages.error(request, 'Parâmetros inválidos para gerar resumo.')
            return redirect(request.META.get('HTTP_REFERER', 'tenants:dashboard'))

        try:
            object_id = int(object_id_raw)
            summary = AISummaryService.request_summary(
                tenant=request.tenant,
                user=request.user,
                content_type_model=content_type_model,
                object_id=object_id,
                force_refresh=force_refresh,
            )
        except ValueError as exc:
            if request.headers.get('x-requested-with') == 'XMLHttpRequest' or 'application/json' in request.headers.get('Accept', ''):
                return JsonResponse({'status': 'error', 'message': str(exc)}, status=400)
            messages.error(request, str(exc))
            return redirect(request.META.get('HTTP_REFERER', 'tenants:dashboard'))
        except Exception as exc:
            logger.error(f'Error requesting AI summary: {exc}', exc_info=True)
            if request.headers.get('x-requested-with') == 'XMLHttpRequest' or 'application/json' in request.headers.get('Accept', ''):
                return JsonResponse({'status': 'error', 'message': 'Erro interno ao processar resumo.'}, status=500)
            messages.error(request, 'Ocorreu um erro ao solicitar o resumo com IA.')
            return redirect(request.META.get('HTTP_REFERER', 'tenants:dashboard'))

        if request.headers.get('x-requested-with') == 'XMLHttpRequest' or 'application/json' in request.headers.get('Accept', ''):
            return JsonResponse({
                'status': 'ok',
                'summary_id': summary.id,
                'summary_status': summary.status,
                'message': 'Resumo com IA solicitado com sucesso.',
            })

        messages.info(request, 'Resumo com IA solicitado! Você será notificado assim que o processamento for concluído.')
        return redirect(request.META.get('HTTP_REFERER', 'tenants:dashboard'))


class SummaryStatusView(TenantRequiredMixin, View):
    '''
    JSON endpoint for client-side polling and status verification of an AISummary.
    '''

    def get(self, request, pk, *args, **kwargs):
        summary = get_object_or_404(AISummary, pk=pk, tenant=request.tenant)
        return JsonResponse({
            'id': summary.id,
            'status': summary.status,
            'content': summary.content,
            'error_code': summary.error_code,
            'error_message': summary.error_message,
            'model_name': summary.model_name,
            'prompt_version': summary.prompt_version,
            'generated_at': summary.generated_at.strftime('%d/%m/%Y %H:%M') if summary.generated_at else None,
            'created_at': summary.created_at.strftime('%d/%m/%Y %H:%M'),
        })


class SummaryLatestView(TenantRequiredMixin, View):
    '''
    Retrieves the latest AISummary for a specific object within the active tenant.
    '''

    def get(self, request, content_type_model, object_id, *args, **kwargs):
        try:
            content_type = ContentType.objects.get(model=content_type_model.lower().strip())
        except ContentType.DoesNotExist:
            raise Http404('Tipo de conteúdo não encontrado.')

        summary = AISummary.objects.filter(
            tenant=request.tenant,
            content_type=content_type,
            object_id=object_id,
        ).order_by('-created_at').first()

        if not summary:
            return JsonResponse({'status': 'none', 'message': 'Nenhum resumo gerado.'}, status=404)

        return JsonResponse({
            'id': summary.id,
            'status': summary.status,
            'content': summary.content,
            'error_code': summary.error_code,
            'error_message': summary.error_message,
            'model_name': summary.model_name,
            'generated_at': summary.generated_at.strftime('%d/%m/%Y %H:%M') if summary.generated_at else None,
        })


class SummaryCardPartialView(TenantRequiredMixin, View):
    '''
    Renders the HTML partial for the AI summary card (used for dynamic refresh/polling in UI).
    '''

    def get(self, request, content_type_model, object_id, *args, **kwargs):
        try:
            content_type = ContentType.objects.get(model=content_type_model.lower().strip())
        except ContentType.DoesNotExist:
            raise Http404('Tipo de conteúdo não encontrado.')

        summary = AISummary.objects.filter(
            tenant=request.tenant,
            content_type=content_type,
            object_id=object_id,
        ).order_by('-created_at').first()

        return render(request, 'ai/includes/summary_card.html', {
            'summary': summary,
            'content_type': content_type_model,
            'object_id': object_id,
        })
