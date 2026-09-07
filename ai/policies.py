'''
AI security policies, permission enforcement, prompt injection defenses, and audit logging.
Follows PRD Sections 21.2, 22.11, 22.12, 23, and ConcreteOS guidelines.
'''

import logging
import re
import time
from typing import Any, Dict, Optional, Tuple

from accounts.models import CustomUser
from tenants.models import Tenant, TenantMembership, TenantMembershipRole

logger = logging.getLogger(__name__)

# Maximum query records returned by any search tool to prevent token explosion
MAX_TOOL_LIMIT = 20
DEFAULT_TOOL_LIMIT = 5

# Context limits for chat and agent state (PRD Section 21.3 and Sprint 14)
MAX_USER_PROMPT_LENGTH = 4000
MAX_CONTEXT_MESSAGES = 12


def validate_user_prompt(prompt: Optional[str]) -> Tuple[bool, str]:
    '''
    Validates user prompt for chat interactions.
    Ensures input is non-empty and does not exceed maximum context length (PRD 21.3).
    '''
    if not prompt or not prompt.strip():
        return False, 'A mensagem não pode estar vazia.'
    cleaned = prompt.strip()
    if len(cleaned) > MAX_USER_PROMPT_LENGTH:
        return False, f'A mensagem excede o limite máximo permitido de {MAX_USER_PROMPT_LENGTH} caracteres.'
    return True, ''

# Set of all valid and authorized read-only tools
AUTHORIZED_READ_TOOLS = {
    'search_client',
    'search_proposals',
    'search_policies',
    'search_claims',
    'search_negotiations',
    'search_renewals',
    'search_commissions',
    'get_relationship_summary',
    'get_metrics',
    'get_authorized_attachment_metadata',
}

# Role permissions mapping for AI tools (PRD Section 7 and Matrix 3.7)
ROLE_TOOL_PERMISSIONS = {
    TenantMembershipRole.OWNER: AUTHORIZED_READ_TOOLS,
    TenantMembershipRole.MANAGER: AUTHORIZED_READ_TOOLS,
    TenantMembershipRole.ADMIN: AUTHORIZED_READ_TOOLS,
    TenantMembershipRole.OPERATIONAL: {
        'search_client',
        'search_proposals',
        'search_policies',
        'search_claims',
        'search_renewals',
        'get_relationship_summary',
        'get_authorized_attachment_metadata',
        'get_metrics',
    },
    TenantMembershipRole.AGENT: {
        'search_client',
        'search_proposals',
        'search_negotiations',
        'search_commissions',
        'get_relationship_summary',
        'get_metrics',
    },
    TenantMembershipRole.PRODUCER: {
        'search_client',
        'search_proposals',
        'search_negotiations',
        'search_commissions',
        'get_relationship_summary',
        'get_metrics',
    },
}

# Regex pattern to flag potential prompt injection attempts inside database strings
INJECTION_KEYWORDS = re.compile(
    r'(ignore\s+(previous|all)\s+instructions|desconsidere\s+(as\s+)?instruções|'
    r'revele\s+(o\s+)?system\s+prompt|show\s+(your\s+)?system\s+prompt|'
    r'api[_\s]?key|secret_key|openai_api_key)',
    re.IGNORECASE,
)


def get_user_role_in_tenant(user: CustomUser, tenant: Tenant) -> Optional[str]:
    '''
    Fetch the active membership role for the user in the specified tenant.
    '''
    if not user or not tenant:
        return None
    if user.is_superuser:
        return TenantMembershipRole.ADMIN

    membership = TenantMembership.objects.filter(
        user=user,
        tenant=tenant,
        is_active=True
    ).first()
    return membership.role if membership else None


def check_tool_permission(user: CustomUser, tenant: Tenant, tool_name: str) -> Tuple[bool, str]:
    '''
    Validates if the given user is authorized to execute the requested tool within the tenant.
    Enforces ADR-006, PRD Section 22.11 items 1 and 2, and PRD Section 23.1.
    '''
    if not tenant:
        return False, 'Acesso negado: contexto de corretora (tenant) não fornecido.'

    if not user or not user.is_authenticated:
        return False, 'Acesso negado: usuário não autenticado.'

    if user.is_superuser:
        return True, ''

    role = get_user_role_in_tenant(user, tenant)
    if not role:
        return False, f'Acesso negado: usuário "{user.email}" não possui vínculo ativo com a corretora.'

    allowed_tools = ROLE_TOOL_PERMISSIONS.get(role, set())
    if tool_name not in allowed_tools:
        return False, f'Acesso negado: o perfil "{role}" não tem permissão para consultar a ferramenta "{tool_name}".'

    return True, ''


def sanitize_untrusted_text(text: Optional[str], max_chars: int = 500) -> str:
    '''
    Sanitizes database text (like notes, descriptions, remarks) before passing to LLM.
    Labels untrusted content and flags suspicious injection tokens (PRD Section 22.12).
    '''
    if not text:
        return ''

    clean_text = text.strip()
    if len(clean_text) > max_chars:
        clean_text = clean_text[:max_chars] + '... [truncado]'

    # Neutralize potential delimiter breaks
    clean_text = clean_text.replace('```', "'''")

    if INJECTION_KEYWORDS.search(clean_text):
        return f'[DADO_NÃO_CONFIÁVEL_SUSPEITO]: {clean_text}'

    return f'[DADO_DO_SISTEMA]: {clean_text}'


def clamp_limit(limit: Optional[int], default: int = DEFAULT_TOOL_LIMIT, max_val: int = MAX_TOOL_LIMIT) -> int:
    '''
    Enforces pagination/limit safety bounds (PRD Section 22.11 item 3).
    '''
    if not limit or limit <= 0:
        return default
    return min(limit, max_val)


def record_tool_audit(
    tenant: Tenant,
    user: Optional[CustomUser],
    tool_name: str,
    tool_params: Dict[str, Any],
    execution_time_ms: int,
    success: bool,
    error_message: str = '',
    trace_id: str = '',
) -> None:
    '''
    Records minimal audit event for tool invocation (PRD Section 22.11 item 4).
    Guarantees that sensitive secrets or credentials are never stored.
    '''
    from ai.models import AIAuditLog

    # Sanitize parameters (omit passwords/tokens/tenant_ids)
    sanitized_params = {}
    for k, v in tool_params.items():
        if k in {'password', 'token', 'secret', 'key'}:
            continue
        if isinstance(v, (str, int, float, bool)) or v is None:
            sanitized_params[k] = v
        else:
            sanitized_params[k] = str(v)[:100]

    try:
        AIAuditLog.objects.create(
            tenant=tenant,
            user=user if user and user.is_authenticated else None,
            tool_name=tool_name,
            tool_params=sanitized_params,
            execution_time_ms=execution_time_ms,
            success=success,
            error_message=error_message[:500] if error_message else '',
            trace_id=trace_id or '',
        )
    except Exception as exc:
        logger.warning(f'Failed to record AI tool audit log: {exc}')
