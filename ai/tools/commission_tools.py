'''
Commissions AI tool: search_commissions.
Follows PRD Sections 22.7, 22.11, and ADR-006.
'''

from typing import Any, Dict, Optional
from django.db.models import Q

from accounts.models import CustomUser
from ai.policies import clamp_limit, get_user_role_in_tenant
from ai.tools.base import execute_tool_with_policy
from commissions.models import Commission
from tenants.models import Tenant, TenantMembershipRole


def search_commissions_fn(
    tenant: Tenant,
    user: CustomUser,
    trace_id: str,
    query: str = '',
    agent_id: Optional[int] = None,
    producer_id: Optional[int] = None,
    status: Optional[str] = None,
    limit: int = 5
) -> Dict[str, Any]:
    '''
    Searches insurance commissions within the active tenant.
    Restricted roles (AGENT, PRODUCER) can only view commissions in their commercial scope.
    '''
    params = {
        'query': query,
        'agent_id': agent_id,
        'producer_id': producer_id,
        'status': status,
        'limit': limit
    }

    def _query() -> Dict[str, Any]:
        clamped = clamp_limit(limit)
        qs = Commission.objects.filter(tenant=tenant).select_related(
            'policy', 'policy__client', 'policy__insurer', 'producer', 'agent'
        )

        role = get_user_role_in_tenant(user, tenant)
        if role == TenantMembershipRole.PRODUCER and not user.is_superuser:
            qs = qs.filter(producer__user=user)
        elif role == TenantMembershipRole.AGENT and not user.is_superuser:
            qs = qs.filter(agent__user=user)

        if agent_id:
            qs = qs.filter(agent_id=agent_id)

        if producer_id:
            qs = qs.filter(producer_id=producer_id)

        if status:
            qs = qs.filter(status=status.upper())

        if query:
            cleaned_query = query.strip()
            qs = qs.filter(
                Q(policy__policy_number__icontains=cleaned_query)
                | Q(policy__client__name__icontains=cleaned_query)
                | Q(policy__insurer__name__icontains=cleaned_query)
            )

        commissions = qs.distinct().order_by('-created_at')[:clamped]
        results = []
        for c in commissions:
            results.append({
                'id': c.id,
                'policy_number': c.policy.policy_number,
                'client_name': c.policy.client.name,
                'insurer_name': c.policy.insurer.name if c.policy.insurer else '',
                'source_amount': str(c.source_amount),
                'percentage': str(c.percentage),
                'commission_amount': str(c.commission_amount),
                'status': c.get_status_display(),
                'created_at': c.created_at.strftime('%Y-%m-%d'),
            })

        return {
            'total_found': len(results),
            'commissions': results,
        }

    return execute_tool_with_policy(
        tool_name='search_commissions',
        tenant=tenant,
        user=user,
        trace_id=trace_id,
        params=params,
        func=_query
    )
