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


# ==============================================================================
# Sprint 14: AI Chat and SSE Streaming Views (RF-25, PRD 19.24, 19.25, 21.2)
# ==============================================================================

from django.conf import settings
from django.http import StreamingHttpResponse
from django.urls import reverse
from ai.models import ConversationStatus, MessageRole, AIConversation, AIMessage as DB_AIMessage
from ai.policies import validate_user_prompt
from ai.services.orchestrator import AIService
from ai.streaming import render_safe_markdown, sanitize_markdown_output


class ChatView(TenantRequiredMixin, View):
    '''
    Main AI Chat interface providing multi-session management, chat history,
    and interactive agent conversation (PRD RF-25, ConcreteOS).
    '''

    def get(self, request, pk=None, *args, **kwargs):
        conversations = AIConversation.objects.filter(
            tenant=request.tenant,
            user=request.user,
            status=ConversationStatus.ACTIVE,
        ).order_by('-updated_at')

        if pk:
            active_conversation = get_object_or_404(
                AIConversation,
                pk=pk,
                tenant=request.tenant,
                user=request.user,
                status=ConversationStatus.ACTIVE,
            )
        else:
            active_conversation = conversations.first()
            if not active_conversation:
                active_conversation = AIService.create_conversation(
                    tenant=request.tenant,
                    user=request.user,
                    title='Nova Conversa',
                )
                conversations = AIConversation.objects.filter(
                    tenant=request.tenant,
                    user=request.user,
                    status=ConversationStatus.ACTIVE,
                ).order_by('-updated_at')

        chat_messages = active_conversation.messages.order_by('created_at')
        model_name = getattr(settings, 'OPENAI_MODEL_NAME', 'gpt-5.5-mini')

        return render(request, 'ai/chat.html', {
            'conversations': conversations,
            'active_conversation': active_conversation,
            'chat_messages': chat_messages,
            'model_name': model_name,
        })


class CreateConversationView(TenantRequiredMixin, View):
    '''
    Creates a new chat session for the active tenant user.
    '''

    def post(self, request, *args, **kwargs):
        title = request.POST.get('title', 'Nova Conversa').strip() or 'Nova Conversa'
        conversation = AIService.create_conversation(
            tenant=request.tenant,
            user=request.user,
            title=title,
        )

        if request.headers.get('x-requested-with') == 'XMLHttpRequest' or 'application/json' in request.headers.get('Accept', ''):
            return JsonResponse({
                'status': 'ok',
                'conversation_id': conversation.id,
                'title': conversation.title,
                'url': reverse('ai:chat_detail', kwargs={'pk': conversation.id}),
            })

        return redirect('ai:chat_detail', pk=conversation.id)


class DeleteConversationView(TenantRequiredMixin, View):
    '''
    Archives/deletes a conversation session scoped to the tenant and user.
    '''

    def post(self, request, pk, *args, **kwargs):
        conv = get_object_or_404(
            AIConversation,
            pk=pk,
            tenant=request.tenant,
            user=request.user,
        )
        conv.archive()

        if request.headers.get('x-requested-with') == 'XMLHttpRequest' or 'application/json' in request.headers.get('Accept', ''):
            return JsonResponse({'status': 'ok', 'message': 'Sessão arquivada com sucesso.'})

        messages.info(request, 'Conversa arquivada.')
        return redirect('ai:chat')


class RenameConversationView(TenantRequiredMixin, View):
    '''
    Renames an active conversation session.
    '''

    def post(self, request, pk, *args, **kwargs):
        conv = get_object_or_404(
            AIConversation,
            pk=pk,
            tenant=request.tenant,
            user=request.user,
            status=ConversationStatus.ACTIVE,
        )
        new_title = request.POST.get('title', '').strip()
        if not new_title:
            if request.headers.get('x-requested-with') == 'XMLHttpRequest' or 'application/json' in request.headers.get('Accept', ''):
                return JsonResponse({'status': 'error', 'message': 'Título não pode ser vazio.'}, status=400)
            messages.error(request, 'O título não pode ser vazio.')
            return redirect('ai:chat_detail', pk=conv.id)

        conv.title = new_title[:255]
        conv.save(update_fields=['title', 'updated_at'])

        if request.headers.get('x-requested-with') == 'XMLHttpRequest' or 'application/json' in request.headers.get('Accept', ''):
            return JsonResponse({'status': 'ok', 'title': conv.title})

        return redirect('ai:chat_detail', pk=conv.id)


class StreamMessageView(TenantRequiredMixin, View):
    '''
    Server-Sent Events (SSE) streaming endpoint for AI conversation messages.
    Streams token chunks and tool status transitions to the browser in real-time.
    Fulfills PRD Section 21.2 and RF-25.
    '''

    def post(self, request, pk, *args, **kwargs):
        conv = get_object_or_404(
            AIConversation,
            pk=pk,
            tenant=request.tenant,
            user=request.user,
            status=ConversationStatus.ACTIVE,
        )

        user_message = request.POST.get('message', '')
        if not user_message and request.content_type == 'application/json':
            try:
                import json
                body = json.loads(request.body.decode('utf-8'))
                user_message = body.get('message', '')
            except Exception:
                user_message = ''

        is_valid, err_msg = validate_user_prompt(user_message)
        if not is_valid:
            if request.headers.get('x-requested-with') == 'XMLHttpRequest' or 'application/json' in request.headers.get('Accept', ''):
                return JsonResponse({'status': 'error', 'message': err_msg}, status=400)

        stream_gen = AIService.stream_agent(
            tenant=request.tenant,
            user=request.user,
            conversation=conv,
            user_message=user_message,
        )

        response = StreamingHttpResponse(stream_gen, content_type='text/event-stream')
        response['Cache-Control'] = 'no-cache'
        response['X-Accel-Buffering'] = 'no'
        return response


class SendMessageView(TenantRequiredMixin, View):
    '''
    Synchronous fallback endpoint for sending messages in AI conversations.
    '''

    def post(self, request, pk, *args, **kwargs):
        conv = get_object_or_404(
            AIConversation,
            pk=pk,
            tenant=request.tenant,
            user=request.user,
            status=ConversationStatus.ACTIVE,
        )

        user_message = request.POST.get('message', '').strip()
        is_valid, err_msg = validate_user_prompt(user_message)
        if not is_valid:
            return JsonResponse({'status': 'error', 'message': err_msg}, status=400)

        # Persist user message
        user_msg = DB_AIMessage.objects.create(
            conversation=conv,
            role=MessageRole.USER,
            content=user_message,
        )
        AIService.auto_title_conversation(conv, user_message)

        history = AIService.load_context_messages(conv, exclude_message_id=user_msg.id)
        result = AIService.run_agent(
            tenant=request.tenant,
            user=request.user,
            user_message=user_message,
            conversation_id=str(conv.id),
            history=history,
        )

        if result.get('status') == 'success':
            content = sanitize_markdown_output(result.get('content', ''))
            assistant_msg = DB_AIMessage.objects.create(
                conversation=conv,
                role=MessageRole.ASSISTANT,
                content=content,
            )
            conv.save(update_fields=['updated_at'])
            return JsonResponse({
                'status': 'ok',
                'conversation_id': conv.id,
                'message_id': assistant_msg.id,
                'content': content,
                'html': render_safe_markdown(content),
            })

        return JsonResponse({
            'status': 'error',
            'message': result.get('content', 'Falha ao processar solicitação.'),
        }, status=500)
