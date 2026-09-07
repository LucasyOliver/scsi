'''
CRM and Pipeline AI tool: search_negotiations.
Follows PRD Sections 22.5, 22.11, and ADR-006.
'''

from typing import Any, Dict, Optional
from django.db.models import Q

from accounts.models import CustomUser
from ai.policies import clamp_limit, get_user_role_in_tenant
from ai.tools.base import execute_tool_with_policy
from crm.models import Negotiation
from tenants.models import Tenant, TenantMembershipRole


def search_negotiations_fn(
    tenant: Tenant,
    user: CustomUser,
    trace_id: str,
    query: str = '',
    client_id: Optional[int] = None,
    pipeline_id: Optional[int] = None,
    stage_id: Optional[int] = None,
    status: Optional[str] = None,
    limit: int = 5
) -> Dict[str, Any]:
    '''
    Searches CRM negotiations and sales opportunities within the active tenant.
    '''
    params = {
        'query': query,
        'client_id': client_id,
        'pipeline_id': pipeline_id,
        'stage_id': stage_id,
        'status': status,
        'limit': limit
    }

    def _query() -> Dict[str, Any]:
        clamped = clamp_limit(limit)
        qs = Negotiation.objects.filter(tenant=tenant).select_related(
            'client', 'pipeline', 'stage', 'producer'
        )

        role = get_user_role_in_tenant(user, tenant)
        if role in {TenantMembershipRole.AGENT, TenantMembershipRole.PRODUCER} and not user.is_superuser:
            qs = qs.filter(producer=user)

        if client_id:
            qs = qs.filter(client_id=client_id)

        if pipeline_id:
            qs = qs.filter(pipeline_id=pipeline_id)

        if stage_id:
            qs = qs.filter(stage_id=stage_id)

        if status:
            qs = qs.filter(status=status.upper())

        if query:
            cleaned_query = query.strip()
            qs = qs.filter(
                Q(title__icontains=cleaned_query)
                | Q(client__name__icontains=cleaned_query)
            )

        negotiations = qs.order_by('-created_at')[:clamped]
        results = []
        for n in negotiations:
            results.append({
                'id': n.id,
                'title': n.title,
                'client_id': n.client_id,
                'client_name': n.client.name,
                'pipeline': n.pipeline.name,
                'stage': n.stage.name,
                'status': n.get_status_display(),
                'value_amount': str(n.value_amount),
                'expected_close_date': str(n.expected_close_date) if n.expected_close_date else '',
                'producer_name': n.producer.get_full_name() if n.producer else 'Não atribuído',
            })

        return {
            'total_found': len(results),
            'negotiations': results,
        }

    return execute_tool_with_policy(
        tool_name='search_negotiations',
        tenant=tenant,
        user=user,
        trace_id=trace_id,
        params=params,
        func=_query
    )
