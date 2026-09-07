'''
Base helper utilities for executing AI tools with security policies, RBAC, and audit logging.
Follows PRD Sections 22.11 and 23.
'''

import functools
import time
from typing import Any, Callable, Dict

from accounts.models import CustomUser
from ai.policies import check_tool_permission, record_tool_audit
from tenants.models import Tenant


def execute_tool_with_policy(
    tool_name: str,
    tenant: Tenant,
    user: CustomUser,
    trace_id: str,
    params: Dict[str, Any],
    func: Callable[[], Dict[str, Any]]
) -> Dict[str, Any]:
    '''
    Executes a tool function wrapped with:
    1. Tenant & user authentication validation
    2. RBAC permission check (PRD Section 22.11 item 2)
    3. Performance timing
    4. Minimal audit logging without sensitive secrets (PRD Section 22.11 item 4)
    5. Structured error handling (PRD Section 22.11 item 5)
    '''
    start_time = time.monotonic()
    success = False
    error_message = ''
    result = {}

    try:
        # Step 1 & 2: Permission check
        allowed, reason = check_tool_permission(user, tenant, tool_name)
        if not allowed:
            error_message = reason
            result = {
                'status': 'error',
                'error_code': 'PERMISSION_DENIED',
                'message': reason,
            }
            return result

        # Step 3: Run underlying business query
        payload = func()
        success = True
        result = {
            'status': 'success',
            'data': payload,
        }
        return result

    except Exception as exc:
        error_message = f'Erro interno ao executar a ferramenta {tool_name}: {str(exc)}'
        result = {
            'status': 'error',
            'error_code': 'TOOL_EXECUTION_ERROR',
            'message': 'Ocorreu um erro ao consultar os dados solicitados.',
        }
        return result

    finally:
        execution_time_ms = int((time.monotonic() - start_time) * 1000)
        record_tool_audit(
            tenant=tenant,
            user=user,
            tool_name=tool_name,
            tool_params=params,
            execution_time_ms=execution_time_ms,
            success=success,
            error_message=error_message,
            trace_id=trace_id,
        )
