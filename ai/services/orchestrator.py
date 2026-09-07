'''
Orchestration service for AI conversations, graph execution, and multi-tenant scoping.
Follows PRD Sections 21.2, 22, 23, and ConcreteOS guidelines.
'''

import logging
import uuid
from typing import Any, Dict, List, Optional
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage

from accounts.models import CustomUser
from ai.graphs.agent_graph import create_agent_graph
from ai.graphs.state import create_initial_state
from tenants.models import Tenant

logger = logging.getLogger(__name__)


class AIService:
    '''
    Service interface for coordinating LangGraph workflows and AI interactions in SCSI.
    '''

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
        Executes the SCSI Copilot agent graph for a given user message within a tenant scope.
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
