'''
Client-related AI tools: search_client and get_relationship_summary.
Follows PRD Sections 22.1, 22.8, 22.11, 22.12, and ADR-006.
'''

from typing import Any, Dict, Optional
from django.db.models import Q

from accounts.models import CustomUser
from ai.policies import clamp_limit, sanitize_untrusted_text
from ai.tools.base import execute_tool_with_policy
from claims.models import Claim
from clients.models import Client
from crm.models import Negotiation
from insurance.models import Policy, Proposal, Renewal
from tenants.models import Tenant


def search_client_fn(
    tenant: Tenant,
    user: CustomUser,
    trace_id: str,
    query: str = '',
    limit: int = 5
) -> Dict[str, Any]:
    '''
    Searches clients strictly within the tenant.
    '''
    params = {'query': query, 'limit': limit}

    def _query() -> Dict[str, Any]:
        clamped = clamp_limit(limit)
        qs = Client.objects.filter(tenant=tenant)

        if query:
            cleaned_query = query.strip()
            qs = qs.filter(
                Q(name__icontains=cleaned_query)
                | Q(tax_id__icontains=cleaned_query)
                | Q(email__icontains=cleaned_query)
                | Q(phone__icontains=cleaned_query)
                | Q(address_city__icontains=cleaned_query)
            )

        clients = qs.order_by('-created_at')[:clamped]
        results = []
        for c in clients:
            results.append({
                'id': c.id,
                'name': c.name,
                'person_type': c.get_person_type_display(),
                'tax_id': c.tax_id,
                'email': c.email,
                'phone': c.phone,
                'city': c.address_city,
                'state': c.address_state,
                'is_active': c.is_active,
                'notes': sanitize_untrusted_text(c.notes),
            })

        return {
            'total_found': len(results),
            'clients': results,
        }

    return execute_tool_with_policy(
        tool_name='search_client',
        tenant=tenant,
        user=user,
        trace_id=trace_id,
        params=params,
        func=_query
    )


def get_relationship_summary_fn(
    tenant: Tenant,
    user: CustomUser,
    trace_id: str,
    client_id: int
) -> Dict[str, Any]:
    '''
    Retrieves a complete 360-degree relationship summary for a client:
    client -> proposals -> policies -> claims -> renewals -> negotiations.
    Follows PRD Section 22.8.
    '''
    params = {'client_id': client_id}

    def _query() -> Dict[str, Any]:
        client = Client.objects.filter(tenant=tenant, id=client_id).first()
        if not client:
            return {
                'found': False,
                'message': f'Cliente com ID {client_id} não encontrado na corretora.'
            }

        # Policies
        policies_qs = Policy.objects.filter(tenant=tenant, client=client).select_related('insurer', 'branch')
        policies = [{
            'id': p.id,
            'policy_number': p.policy_number,
            'insurer': p.insurer.name if p.insurer else '',
            'branch': p.branch.name if p.branch else '',
            'status': p.get_status_display(),
            'start_date': str(p.start_date) if p.start_date else '',
            'end_date': str(p.end_date) if p.end_date else '',
            'premium_amount': str(p.premium_amount),
        } for p in policies_qs[:10]]

        # Proposals
        proposals_qs = Proposal.objects.filter(tenant=tenant, client=client).select_related('insurer', 'branch')
        proposals = [{
            'id': pr.id,
            'proposal_number': pr.number,
            'insurer': pr.insurer.name if pr.insurer else '',
            'status': pr.get_status_display(),
            'premium_amount': str(pr.premium_amount),
            'valid_until': str(pr.valid_until) if pr.valid_until else '',
        } for pr in proposals_qs[:10]]

        # Claims (linked to client policies)
        claims_qs = Claim.objects.filter(tenant=tenant, policy__client=client).select_related('policy')
        claims = [{
            'id': cl.id,
            'claim_number': cl.claim_number,
            'policy_number': cl.policy.policy_number,
            'status': cl.get_status_display(),
            'event_date': str(cl.event_date) if cl.event_date else '',
            'amount': str(cl.amount),
            'description': sanitize_untrusted_text(cl.description),
        } for cl in claims_qs[:10]]

        # Renewals (linked to client policies)
        renewals_qs = Renewal.objects.filter(tenant=tenant, policy__client=client).select_related('policy')
        renewals = [{
            'id': rn.id,
            'policy_number': rn.policy.policy_number,
            'status': rn.get_status_display(),
            'target_date': str(rn.target_date) if rn.target_date else '',
            'notes': sanitize_untrusted_text(rn.notes),
        } for rn in renewals_qs[:10]]

        # CRM Negotiations
        negotiations_qs = Negotiation.objects.filter(tenant=tenant, client=client).select_related('pipeline', 'stage')
        negotiations = [{
            'id': ng.id,
            'title': ng.title,
            'pipeline': ng.pipeline.name,
            'stage': ng.stage.name,
            'status': ng.get_status_display(),
            'value_amount': str(ng.value_amount),
            'expected_close_date': str(ng.expected_close_date) if ng.expected_close_date else '',
        } for ng in negotiations_qs[:10]]

        return {
            'found': True,
            'client': {
                'id': client.id,
                'name': client.name,
                'person_type': client.get_person_type_display(),
                'tax_id': client.tax_id,
                'email': client.email,
                'phone': client.phone,
                'city': client.address_city,
                'state': client.address_state,
                'notes': sanitize_untrusted_text(client.notes),
            },
            'summary_counts': {
                'total_policies': policies_qs.count(),
                'total_proposals': proposals_qs.count(),
                'total_claims': claims_qs.count(),
                'total_renewals': renewals_qs.count(),
                'total_negotiations': negotiations_qs.count(),
            },
            'policies': policies,
            'proposals': proposals,
            'claims': claims,
            'renewals': renewals,
            'negotiations': negotiations,
        }

    return execute_tool_with_policy(
        tool_name='get_relationship_summary',
        tenant=tenant,
        user=user,
        trace_id=trace_id,
        params=params,
        func=_query
    )
