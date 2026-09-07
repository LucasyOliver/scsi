'''
Claims AI tool: search_claims.
Follows PRD Sections 22.4, 22.11, and ADR-006.
'''

from typing import Any, Dict, Optional
from django.db.models import Q

from accounts.models import CustomUser
from ai.policies import clamp_limit, sanitize_untrusted_text
from ai.tools.base import execute_tool_with_policy
from claims.models import Claim
from tenants.models import Tenant


def search_claims_fn(
    tenant: Tenant,
    user: CustomUser,
    trace_id: str,
    query: str = '',
    client_id: Optional[int] = None,
    policy_id: Optional[int] = None,
    status: Optional[str] = None,
    limit: int = 5
) -> Dict[str, Any]:
    '''
    Searches insurance claims (sinistros) within the active tenant.
    '''
    params = {
        'query': query,
        'client_id': client_id,
        'policy_id': policy_id,
        'status': status,
        'limit': limit
    }

    def _query() -> Dict[str, Any]:
        clamped = clamp_limit(limit)
        qs = Claim.objects.filter(tenant=tenant).select_related('policy', 'policy__client', 'covered_item')

        if client_id:
            qs = qs.filter(policy__client_id=client_id)

        if policy_id:
            qs = qs.filter(policy_id=policy_id)

        if status:
            qs = qs.filter(status=status.upper())

        if query:
            cleaned_query = query.strip()
            qs = qs.filter(
                Q(claim_number__icontains=cleaned_query)
                | Q(policy__policy_number__icontains=cleaned_query)
                | Q(policy__client__name__icontains=cleaned_query)
                | Q(description__icontains=cleaned_query)
            )

        claims = qs.order_by('-event_date')[:clamped]
        results = []
        for c in claims:
            results.append({
                'id': c.id,
                'claim_number': c.claim_number,
                'policy_id': c.policy_id,
                'policy_number': c.policy.policy_number,
                'client_name': c.policy.client.name,
                'covered_item': str(c.covered_item) if c.covered_item else '',
                'status': c.get_status_display(),
                'event_date': str(c.event_date) if c.event_date else '',
                'reported_at': c.reported_at.strftime('%Y-%m-%d %H:%M') if c.reported_at else '',
                'amount': str(c.amount),
                'description': sanitize_untrusted_text(c.description),
            })

        return {
            'total_found': len(results),
            'claims': results,
        }

    return execute_tool_with_policy(
        tool_name='search_claims',
        tenant=tenant,
        user=user,
        trace_id=trace_id,
        params=params,
        func=_query
    )
