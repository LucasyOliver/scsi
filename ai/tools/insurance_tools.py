'''
Insurance-related AI tools: search_proposals, search_policies, search_renewals.
Follows PRD Sections 22.2, 22.3, 22.6, 22.11, and ADR-006.
'''

from typing import Any, Dict, Optional
from django.db.models import Q

from accounts.models import CustomUser
from ai.policies import clamp_limit, sanitize_untrusted_text
from ai.tools.base import execute_tool_with_policy
from insurance.models import Policy, Proposal, Renewal
from tenants.models import Tenant


def search_proposals_fn(
    tenant: Tenant,
    user: CustomUser,
    trace_id: str,
    query: str = '',
    client_id: Optional[int] = None,
    status: Optional[str] = None,
    limit: int = 5
) -> Dict[str, Any]:
    '''
    Searches insurance proposals within the active tenant.
    '''
    params = {'query': query, 'client_id': client_id, 'status': status, 'limit': limit}

    def _query() -> Dict[str, Any]:
        clamped = clamp_limit(limit)
        qs = Proposal.objects.filter(tenant=tenant).select_related('client', 'insurer', 'branch')

        if client_id:
            qs = qs.filter(client_id=client_id)

        if status:
            qs = qs.filter(status=status.upper())

        if query:
            cleaned_query = query.strip()
            qs = qs.filter(
                Q(number__icontains=cleaned_query)
                | Q(client__name__icontains=cleaned_query)
                | Q(insurer__name__icontains=cleaned_query)
            )

        proposals = qs.order_by('-created_at')[:clamped]
        results = []
        for p in proposals:
            results.append({
                'id': p.id,
                'proposal_number': p.number,
                'client_id': p.client_id,
                'client_name': p.client.name,
                'insurer_name': p.insurer.name if p.insurer else '',
                'branch_name': p.branch.name if p.branch else '',
                'status': p.get_status_display(),
                'premium_amount': str(p.premium_amount),
                'insured_amount': str(p.insured_amount),
                'valid_until': str(p.valid_until) if p.valid_until else '',
                'notes': sanitize_untrusted_text(p.notes),
            })

        return {
            'total_found': len(results),
            'proposals': results,
        }

    return execute_tool_with_policy(
        tool_name='search_proposals',
        tenant=tenant,
        user=user,
        trace_id=trace_id,
        params=params,
        func=_query
    )


def search_policies_fn(
    tenant: Tenant,
    user: CustomUser,
    trace_id: str,
    query: str = '',
    client_id: Optional[int] = None,
    status: Optional[str] = None,
    insurer_id: Optional[int] = None,
    branch_id: Optional[int] = None,
    limit: int = 5
) -> Dict[str, Any]:
    '''
    Searches insurance policies within the active tenant.
    '''
    params = {
        'query': query,
        'client_id': client_id,
        'status': status,
        'insurer_id': insurer_id,
        'branch_id': branch_id,
        'limit': limit
    }

    def _query() -> Dict[str, Any]:
        clamped = clamp_limit(limit)
        qs = Policy.objects.filter(tenant=tenant).select_related('client', 'insurer', 'branch')

        if client_id:
            qs = qs.filter(client_id=client_id)

        if insurer_id:
            qs = qs.filter(insurer_id=insurer_id)

        if branch_id:
            qs = qs.filter(branch_id=branch_id)

        if status:
            qs = qs.filter(status=status.upper())

        if query:
            cleaned_query = query.strip()
            qs = qs.filter(
                Q(policy_number__icontains=cleaned_query)
                | Q(client__name__icontains=cleaned_query)
                | Q(insurer__name__icontains=cleaned_query)
            )

        policies = qs.order_by('-start_date')[:clamped]
        results = []
        for p in policies:
            results.append({
                'id': p.id,
                'policy_number': p.policy_number,
                'client_id': p.client_id,
                'client_name': p.client.name,
                'insurer_name': p.insurer.name if p.insurer else '',
                'branch_name': p.branch.name if p.branch else '',
                'status': p.get_status_display(),
                'start_date': str(p.start_date) if p.start_date else '',
                'end_date': str(p.end_date) if p.end_date else '',
                'premium_amount': str(p.premium_amount),
                'commission_amount': str(p.commission_amount),
                'notes': sanitize_untrusted_text(p.notes),
            })

        return {
            'total_found': len(results),
            'policies': results,
        }

    return execute_tool_with_policy(
        tool_name='search_policies',
        tenant=tenant,
        user=user,
        trace_id=trace_id,
        params=params,
        func=_query
    )


def search_renewals_fn(
    tenant: Tenant,
    user: CustomUser,
    trace_id: str,
    query: str = '',
    client_id: Optional[int] = None,
    status: Optional[str] = None,
    limit: int = 5
) -> Dict[str, Any]:
    '''
    Searches insurance renewals within the active tenant.
    Follows PRD Section 22.6.
    '''
    params = {'query': query, 'client_id': client_id, 'status': status, 'limit': limit}

    def _query() -> Dict[str, Any]:
        clamped = clamp_limit(limit)
        qs = Renewal.objects.filter(tenant=tenant).select_related(
            'policy', 'policy__client', 'policy__insurer', 'renewed_policy'
        )

        if client_id:
            qs = qs.filter(policy__client_id=client_id)

        if status:
            qs = qs.filter(status=status.upper())

        if query:
            cleaned_query = query.strip()
            qs = qs.filter(
                Q(policy__policy_number__icontains=cleaned_query)
                | Q(policy__client__name__icontains=cleaned_query)
            )

        renewals = qs.order_by('target_date')[:clamped]
        results = []
        for r in renewals:
            results.append({
                'id': r.id,
                'policy_number': r.policy.policy_number,
                'renewed_policy_number': r.renewed_policy.policy_number if r.renewed_policy else '',
                'client_name': r.policy.client.name,
                'status': r.get_status_display(),
                'target_date': str(r.target_date) if r.target_date else '',
                'notes': sanitize_untrusted_text(r.notes),
            })

        return {
            'total_found': len(results),
            'renewals': results,
        }

    return execute_tool_with_policy(
        tool_name='search_renewals',
        tenant=tenant,
        user=user,
        trace_id=trace_id,
        params=params,
        func=_query
    )
