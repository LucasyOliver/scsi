'''
Orchestration service for AI conversations, graph execution, and multi-tenant scoping.
Follows PRD Sections 19.24, 19.25, 21.2, 21.3, 22, 23, and Sprint 14 roadmap.
'''

import json
import logging
import uuid
from typing import Any, Dict, Generator, List, Optional
from langchain_core.messages import AIMessage as LangChainAIMessage, BaseMessage, HumanMessage, SystemMessage

from accounts.models import CustomUser
from ai.graphs.agent_graph import create_agent_graph
from ai.graphs.state import create_initial_state
from ai.models import (
    AIConversation,
    AIMessage as DB_AIMessage,
    ConversationStatus,
    MessageRole,
)
from ai.policies import (
    MAX_CONTEXT_MESSAGES,
    MAX_USER_PROMPT_LENGTH,
    validate_user_prompt,
)
from ai.streaming import render_safe_markdown, sanitize_markdown_output, stream_sse_event
from tenants.models import Tenant

logger = logging.getLogger(__name__)


class AIService:
    '''
    Service interface for coordinating LangGraph workflows, multi-session chat persistence,
    context limits, and SSE streaming in SCSI.
    '''

    @classmethod
    def get_or_create_active_conversation(
        cls,
        tenant: Tenant,
        user: CustomUser,
        conversation_id: Optional[int] = None,
    ) -> AIConversation:
        '''
        Retrieves a specific active conversation or the latest for the tenant/user,
        or creates a new one if none exists (PRD Section 19.24).
        '''
        if conversation_id:
            conv = AIConversation.objects.filter(
                pk=conversation_id,
                tenant=tenant,
                user=user,
                status=ConversationStatus.ACTIVE,
            ).first()
            if conv:
                return conv

        # Fallback to latest active conversation
        latest = AIConversation.objects.filter(
            tenant=tenant,
            user=user,
            status=ConversationStatus.ACTIVE,
        ).order_by('-updated_at').first()

        if latest:
            return latest

        # Create brand new session
        return AIConversation.objects.create(
            tenant=tenant,
            user=user,
            title='Nova Conversa',
            status=ConversationStatus.ACTIVE,
        )

    @classmethod
    def create_conversation(
        cls,
        tenant: Tenant,
        user: CustomUser,
        title: str = 'Nova Conversa',
    ) -> AIConversation:
        '''
        Explicitly creates a new chat session for the authenticated user in the current tenant.
        '''
        return AIConversation.objects.create(
            tenant=tenant,
            user=user,
            title=title.strip() or 'Nova Conversa',
            status=ConversationStatus.ACTIVE,
        )

    @classmethod
    def archive_conversation(
        cls,
        tenant: Tenant,
        user: CustomUser,
        conversation_id: int,
    ) -> bool:
        '''
        Archives a conversation session scoped to tenant and user.
        '''
        conv = AIConversation.objects.filter(
            pk=conversation_id,
            tenant=tenant,
            user=user,
        ).first()
        if not conv:
            return False
        conv.archive()
        return True

    @classmethod
    def rename_conversation(
        cls,
        tenant: Tenant,
        user: CustomUser,
        conversation_id: int,
        new_title: str,
    ) -> bool:
        '''
        Renames a conversation session.
        '''
        conv = AIConversation.objects.filter(
            pk=conversation_id,
            tenant=tenant,
            user=user,
            status=ConversationStatus.ACTIVE,
        ).first()
        if not conv:
            return False
        cleaned_title = new_title.strip()[:255] or 'Conversa sem título'
        conv.title = cleaned_title
        conv.save(update_fields=['title', 'updated_at'])
        return True

    @classmethod
    def load_context_messages(
        cls,
        conversation: AIConversation,
        exclude_message_id: Optional[int] = None,
        max_messages: int = MAX_CONTEXT_MESSAGES,
    ) -> List[BaseMessage]:
        '''
        Retrieves recent message history applying context window limits (PRD Section 21.3).
        Enforces maximum context messages to prevent token explosion.
        '''
        qs = conversation.messages.all()
        if exclude_message_id:
            qs = qs.exclude(pk=exclude_message_id)

        recent_objs = list(qs.order_by('-created_at')[:max_messages])
        # Invert to chronological order
        recent_objs.reverse()

        context_messages: List[BaseMessage] = []
        for msg in recent_objs:
            if msg.role == MessageRole.USER:
                context_messages.append(HumanMessage(content=msg.content))
            elif msg.role == MessageRole.ASSISTANT:
                context_messages.append(LangChainAIMessage(content=msg.content))

        return context_messages

    @classmethod
    def auto_title_conversation(
        cls,
        conversation: AIConversation,
        prompt: str,
    ) -> None:
        '''
        Automatically sets a concise conversation title from the first user prompt.
        '''
        if conversation.title in ('Nova Conversa', 'Nova conversa', '', 'Nova Conversa '):
            first_line = prompt.strip().split('\n')[0].strip()
            new_title = first_line[:40]
            if len(first_line) > 40:
                new_title += '...'
            conversation.title = new_title
            conversation.save(update_fields=['title', 'updated_at'])

    @classmethod
    def stream_agent(
        cls,
        tenant: Tenant,
        user: CustomUser,
        conversation: AIConversation,
        user_message: str,
        llm: Optional[Any] = None,
    ) -> Generator[str, None, None]:
        '''
        Executes the agent graph and streams tokens, tool states, and session metadata
        over Server-Sent Events (SSE) (PRD Section 21.2, RF-25).
        Persists both user and assistant messages into the database.
        '''
        # 1. Authorization check
        if not tenant:
            yield stream_sse_event('error', json.dumps({'error': 'Contexto de corretora ausente.'}, ensure_ascii=False))
            return

        if not user or not getattr(user, 'is_authenticated', False):
            yield stream_sse_event('error', json.dumps({'error': 'Usuário não autenticado.'}, ensure_ascii=False))
            return

        if conversation.tenant_id != tenant.id or conversation.user_id != user.id:
            yield stream_sse_event('error', json.dumps({'error': 'Conversa não pertence a este usuário ou corretora.'}, ensure_ascii=False))
            return

        # 2. Input validation and context limits
        is_valid, error_msg = validate_user_prompt(user_message)
        if not is_valid:
            yield stream_sse_event('error', json.dumps({'error': error_msg}, ensure_ascii=False))
            return

        current_trace_id = f'ai-trace-{uuid.uuid4().hex[:12]}'

        # 3. Persist user message in DB
        user_db_msg = DB_AIMessage.objects.create(
            conversation=conversation,
            role=MessageRole.USER,
            content=user_message.strip(),
        )

        # 4. Auto-title session if needed
        cls.auto_title_conversation(conversation, user_message)
        yield stream_sse_event('session', json.dumps({
            'conversation_id': conversation.id,
            'title': conversation.title,
        }, ensure_ascii=False))

        # 5. Build context with sliding window history
        history = cls.load_context_messages(conversation, exclude_message_id=user_db_msg.id)
        current_messages = history + [HumanMessage(content=user_message.strip())]

        initial_state = create_initial_state(
            tenant_id=tenant.id,
            user_id=user.id,
            messages=current_messages,
            conversation_id=str(conversation.id),
            context_data={
                'tenant_name': tenant.name,
                'user_email': user.email,
            },
            trace_id=current_trace_id,
        )

        # 6. Stream graph execution
        full_response_text = ''
        last_tool_name = ''
        try:
            app = create_agent_graph(tenant=tenant, user=user, trace_id=current_trace_id, llm=llm)

            for step in app.stream(initial_state, stream_mode='updates'):
                # Tools node execution
                if 'tools' in step:
                    tools_step = step['tools']
                    tool_messages = tools_step.get('messages', [])
                    for tmsg in tool_messages:
                        tname = getattr(tmsg, 'name', '') or last_tool_name or 'ferramenta'
                        yield stream_sse_event('tool_end', json.dumps({
                            'tool': tname,
                            'status': 'success',
                        }, ensure_ascii=False))

                # Agent node execution
                if 'agent' in step:
                    agent_step = step['agent']
                    agent_messages = agent_step.get('messages', [])
                    for amsg in agent_messages:
                        # Check tool calls
                        tool_calls = getattr(amsg, 'tool_calls', None) or []
                        if tool_calls:
                            for tc in tool_calls:
                                tool_name = tc.get('name', 'ferramenta')
                                last_tool_name = tool_name
                                yield stream_sse_event('tool_start', json.dumps({
                                    'tool': tool_name,
                                    'args': tc.get('args', {}),
                                }, ensure_ascii=False))
                        elif amsg.content:
                            full_response_text = amsg.content
                            # Token / Word streaming delivery for responsive UI
                            words = full_response_text.split(' ')
                            for i, w in enumerate(words):
                                token_chunk = w + (' ' if i < len(words) - 1 else '')
                                yield stream_sse_event('token', json.dumps({'token': token_chunk}, ensure_ascii=False))

            # 7. Persist assistant message in DB
            clean_content = sanitize_markdown_output(full_response_text)
            assistant_db_msg = DB_AIMessage.objects.create(
                conversation=conversation,
                role=MessageRole.ASSISTANT,
                content=clean_content,
                tool_name=last_tool_name,
            )
            conversation.save(update_fields=['updated_at'])

            # 8. Signal stream completion
            yield stream_sse_event('done', json.dumps({
                'conversation_id': conversation.id,
                'message_id': assistant_db_msg.id,
                'content': clean_content,
                'html': render_safe_markdown(clean_content),
            }, ensure_ascii=False))

        except Exception as exc:
            logger.error(f'Error streaming AI agent graph [trace={current_trace_id}]: {exc}', exc_info=True)
            user_facing_error = 'Desculpe, ocorreu uma falha ao processar sua solicitação no assistente inteligente.'
            if 'Rate Limit' in str(exc) or '429' in str(exc):
                user_facing_error = 'O limite temporário de requisições de IA foi atingido. Por favor, aguarde alguns instantes.'

            yield stream_sse_event('error', json.dumps({'error': user_facing_error}, ensure_ascii=False))

    @classmethod
    def run_agent(
        cls,
        tenant: Tenant,
        user: CustomUser,
        user_message: str,
        conversation_id: Optional[str] = None,
        history: Optional[List[BaseMessage]] = None,
        trace_id: Optional[str] = None,
        llm: Optional[Any] = None,
    ) -> Dict[str, Any]:
        '''
        Executes the SCSI Copilot agent graph synchronously for a given user message within a tenant scope.
        '''
        if not tenant:
            return {
                'status': 'error',
                'error_code': 'TENANT_REQUIRED',
                'content': 'Acesso não autorizado: contexto de corretora ausente.',
            }

        if not user or not getattr(user, 'is_authenticated', False) or not getattr(user, 'pk', None):
            return {
                'status': 'error',
                'error_code': 'AUTH_REQUIRED',
                'content': 'Acesso não autorizado: usuário não autenticado.',
            }

        is_valid, error_msg = validate_user_prompt(user_message)
        if not is_valid:
            return {
                'status': 'error',
                'error_code': 'INVALID_PROMPT',
                'content': error_msg,
            }

        current_trace_id = trace_id or f'ai-trace-{uuid.uuid4().hex[:12]}'
        messages: List[BaseMessage] = list(history or [])
        messages.append(HumanMessage(content=user_message))

        initial_state = create_initial_state(
            tenant_id=tenant.id,
            user_id=user.id,
            messages=messages,
            conversation_id=conversation_id,
            context_data={
                'tenant_name': tenant.name,
                'user_email': user.email,
            },
            trace_id=current_trace_id,
        )

        try:
            app = create_agent_graph(tenant=tenant, user=user, trace_id=current_trace_id, llm=llm)
            final_state = app.invoke(initial_state)

            final_messages = final_state.get('messages', [])
            last_message = final_messages[-1] if final_messages else None
            response_content = last_message.content if last_message else ''

            return {
                'status': 'success',
                'content': response_content,
                'trace_id': current_trace_id,
                'conversation_id': conversation_id,
                'messages': final_messages,
            }

        except Exception as exc:
            logger.error(f'Error executing AI agent graph [trace={current_trace_id}]: {exc}', exc_info=True)
            return {
                'status': 'error',
                'error_code': 'GRAPH_EXECUTION_ERROR',
                'content': 'Desculpe, ocorreu uma falha ao processar sua solicitação no assistente inteligente.',
                'trace_id': current_trace_id,
            }
