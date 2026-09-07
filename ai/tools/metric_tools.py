'''
Metrics and attachment metadata AI tools: get_metrics and get_authorized_attachment_metadata.
Follows PRD Sections 22.9, 22.10, 22.11, and ADR-006.
'''

from typing import Any, Dict, Optional
from django.contrib.contenttypes.models import ContentType

from accounts.models import CustomUser
from ai.policies import clamp_limit
from ai.tools.base import execute_tool_with_policy
from files.models import Attachment
from tenants.models import Tenant
from tenants.services import DashboardService


def get_metrics_fn(
    tenant: Tenant,
    user: CustomUser,
    trace_id: str,
    metric_group: str = 'all'
) -> Dict[str, Any]:
    '''
    Retrieves aggregated domain metrics (KPIs) within the tenant without dumping raw rows.
    Follows PRD Section 22.9.
    '''
    params = {'metric_group': metric_group}

    def _query() -> Dict[str, Any]:
        data = DashboardService.get_dashboard_data(
            tenant=tenant,
            user=user,
            force_refresh=False
        )

        group = (metric_group or 'all').lower().strip()
        if group == 'clients':
            return {'client_stats': data.get('client_stats', {})}
        if group == 'proposals':
            return {'proposal_stats': data.get('proposal_stats', {})}
        if group == 'policies':
            return {'policy_stats': data.get('policy_stats', {})}
        if group == 'claims':
            return {'claim_stats': data.get('claim_stats', {})}
        if group == 'renewals':
            return {'renewal_stats': data.get('renewal_stats', {})}
        if group == 'commissions':
            return {'commission_stats': data.get('commission_stats', {})}
        if group in {'crm', 'funnel', 'negotiations'}:
            return {'funnel_stats': data.get('funnel_stats', {})}

        # Returns summary KPIs across all modules
        return {
            'client_stats': data.get('client_stats', {}),
            'proposal_stats': data.get('proposal_stats', {}),
            'policy_stats': data.get('policy_stats', {}),
            'claim_stats': data.get('claim_stats', {}),
            'renewal_stats': data.get('renewal_stats', {}),
            'commission_stats': data.get('commission_stats', {}),
            'funnel_stats': data.get('funnel_stats', {}),
        }

    return execute_tool_with_policy(
        tool_name='get_metrics',
        tenant=tenant,
        user=user,
        trace_id=trace_id,
        params=params,
        func=_query
    )


def get_authorized_attachment_metadata_fn(
    tenant: Tenant,
    user: CustomUser,
    trace_id: str,
    entity_type: str,
    entity_id: int,
    limit: int = 5
) -> Dict[str, Any]:
    '''
    Retrieves authorized attachment metadata for an entity.
    Follows PRD Section 22.10.
    '''
    params = {'entity_type': entity_type, 'entity_id': entity_id, 'limit': limit}

    def _query() -> Dict[str, Any]:
        clamped = clamp_limit(limit)
        try:
            ct = ContentType.objects.get(model=entity_type.lower().strip())
        except ContentType.DoesNotExist:
            return {'total_found': 0, 'attachments': [], 'message': f'Tipo de entidade "{entity_type}" não reconhecido.'}

        attachments = Attachment.objects.filter(
            tenant=tenant,
            content_type=ct,
            object_id=entity_id
        ).order_by('-created_at')[:clamped]

        results = []
        for att in attachments:
            results.append({
                'id': att.id,
                'original_name': att.original_name,
                'mime_type': att.mime_type,
                'size_bytes': att.size_bytes,
                'uploaded_at': att.created_at.strftime('%Y-%m-%d %H:%M'),
            })

        return {
            'total_found': len(results),
            'attachments': results,
        }

    return execute_tool_with_policy(
        tool_name='get_authorized_attachment_metadata',
        tenant=tenant,
        user=user,
        trace_id=trace_id,
        params=params,
        func=_query
    )
