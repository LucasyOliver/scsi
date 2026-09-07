'''
LangGraph agent workflow definition for SCSI Copilot.
Follows PRD Sections 21.1, 21.2, 21.3, 21.4, 22, and 23.
'''

import logging
from typing import Any, Dict, List, Optional
from django.conf import settings
from langchain_core.messages import BaseMessage, SystemMessage
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from accounts.models import CustomUser
from ai.graphs.state import AgentState
from ai.policies import get_user_role_in_tenant
from ai.prompts.system import build_system_prompt
from ai.tools.registry import get_agent_tools
from tenants.models import Tenant

logger = logging.getLogger(__name__)


def get_default_llm():
    '''
    Instantiates the default OpenAI Chat model (GPT-5.5-mini) per PRD Section 21.4.
    '''
    model_name = getattr(settings, 'OPENAI_MODEL_NAME', 'gpt-5.5-mini')
    api_key = getattr(settings, 'OPENAI_API_KEY', '') or 'sk-placeholder'
    return ChatOpenAI(
        model=model_name,
        api_key=api_key,
        temperature=0.1,
        max_retries=2,
        request_timeout=30.0,
    )


def create_agent_graph(
    tenant: Tenant,
    user: CustomUser,
    trace_id: str = '',
    llm: Optional[Any] = None,
    checkpointer: Optional[Any] = None,
):
    '''
    Builds and compiles the LangGraph StateGraph workflow for SCSI Copilot.
    Strictly binds tenant and user context to tool closures, preventing injection.
    '''
    tools = get_agent_tools(tenant, user, trace_id=trace_id)
    active_llm = llm if llm is not None else get_default_llm()
    llm_with_tools = active_llm.bind_tools(tools)

    user_name = user.get_full_name() or user.email if user else ''
    user_role = get_user_role_in_tenant(user, tenant) or ''
    system_prompt_text = build_system_prompt(tenant.name if tenant else '', user_name, user_role)
    system_message = SystemMessage(content=system_prompt_text)

    def agent_node(state: AgentState) -> Dict[str, Any]:
        '''
        Agent node: prepares prompt context and invokes the LLM.
        '''
        raw_messages = list(state.get('messages', []))
        # Ensure system prompt is the first message in the conversation
        if not raw_messages or not isinstance(raw_messages[0], SystemMessage):
            messages_to_send = [system_message] + raw_messages
        else:
            messages_to_send = raw_messages

        response = llm_with_tools.invoke(messages_to_send)
        return {'messages': [response]}

    workflow = StateGraph(AgentState)

    # Register Nodes
    workflow.add_node('agent', agent_node)
    workflow.add_node('tools', ToolNode(tools))

    # Register Edges
    workflow.add_edge(START, 'agent')
    workflow.add_conditional_edges('agent', tools_condition)
    workflow.add_edge('tools', 'agent')

    return workflow.compile(checkpointer=checkpointer)
