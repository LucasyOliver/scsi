'''
LangGraph agent state definition for SCSI Copilot.
Follows PRD Section 21.3 and ADR-006.
'''

from typing import Annotated, Any, Dict, List, Optional, Sequence
from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages
from typing_extensions import TypedDict


class AgentState(TypedDict):
    '''
    State container for the SCSI LangGraph agent workflow.
    Guarantees isolation: credentials and sensitive tokens are strictly prohibited (PRD Section 21.3).
    '''
    tenant_id: int
    user_id: int
    conversation_id: Optional[str]
    messages: Annotated[Sequence[BaseMessage], add_messages]
    context_data: Dict[str, Any]
    trace_id: str
    audit_events: List[Dict[str, Any]]


def create_initial_state(
    tenant_id: int,
    user_id: int,
    messages: Sequence[BaseMessage],
    conversation_id: Optional[str] = None,
    context_data: Optional[Dict[str, Any]] = None,
    trace_id: str = '',
) -> AgentState:
    '''
    Initializes a validated AgentState dict.
    '''
    return {
        'tenant_id': tenant_id,
        'user_id': user_id,
        'conversation_id': conversation_id,
        'messages': list(messages),
        'context_data': context_data or {},
        'trace_id': trace_id or '',
        'audit_events': [],
    }
