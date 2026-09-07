'''
Registry and factory for LangChain tools in SCSI.
Constructs tenant-bound StructuredTools with RBAC and policy checks.
Follows PRD Section 22 and ADR-006.
'''

import json
from typing import Any, Dict, List, Optional
from langchain_core.tools import StructuredTool

from accounts.models import CustomUser
from ai.tools.claim_tools import search_claims_fn
from ai.tools.client_tools import get_relationship_summary_fn, search_client_fn
from ai.tools.commission_tools import search_commissions_fn
from ai.tools.crm_tools import search_negotiations_fn
from ai.tools.insurance_tools import (
    search_policies_fn,
    search_proposals_fn,
    search_renewals_fn,
)
from ai.tools.metric_tools import (
    get_authorized_attachment_metadata_fn,
    get_metrics_fn,
)
from tenants.models import Tenant


def get_agent_tools(tenant: Tenant, user: CustomUser, trace_id: str = '') -> List[StructuredTool]:
    '''
    Builds the suite of read-only LangChain tools scoped to the active tenant and user.
    Enforces ADR-006: LLM parameters are strictly typed, and tenant/user context
    is bound securely from the backend session, preventing tenant injection or tampering.
    '''

    def search_client(query: str = '', limit: int = 5) -> str:
        '''
        Busca clientes cadastrados na corretora pelo nome, CPF, CNPJ, e-mail, telefone ou cidade.
        Retorna dados cadastrais mínimos e observações sanitizadas.
        '''
        res = search_client_fn(tenant, user, trace_id, query=query, limit=limit)
        return json.dumps(res, ensure_ascii=False)

    def search_proposals(
        query: str = '',
        client_id: Optional[int] = None,
        status: Optional[str] = None,
        limit: int = 5
    ) -> str:
        '''
        Consulta cotações e propostas comerciais de seguros da corretora.
        Permite filtrar por número da proposta, nome do cliente, seguradora e status (ex: DRAFT, QUOTED, ACCEPTED, CONVERTED).
        '''
        res = search_proposals_fn(tenant, user, trace_id, query=query, client_id=client_id, status=status, limit=limit)
        return json.dumps(res, ensure_ascii=False)

    def search_policies(
        query: str = '',
        client_id: Optional[int] = None,
        status: Optional[str] = None,
        insurer_id: Optional[int] = None,
        branch_id: Optional[int] = None,
        limit: int = 5
    ) -> str:
        '''
        Consulta apólices ativas ou emitidas da corretora.
        Permite filtrar por número da apólice, código CI, cliente, seguradora e status (ex: ACTIVE, CANCELLED, EXPIRED).
        '''
        res = search_policies_fn(
            tenant, user, trace_id,
            query=query, client_id=client_id, status=status,
            insurer_id=insurer_id, branch_id=branch_id, limit=limit
        )
        return json.dumps(res, ensure_ascii=False)

    def search_claims(
        query: str = '',
        client_id: Optional[int] = None,
        policy_id: Optional[int] = None,
        status: Optional[str] = None,
        limit: int = 5
    ) -> str:
        '''
        Consulta sinistros notificados ou regulados na corretora.
        Permite filtrar por número do sinistro, apólice, cliente e status (ex: OPEN, UNDER_REVIEW, APPROVED, PAID).
        '''
        res = search_claims_fn(
            tenant, user, trace_id,
            query=query, client_id=client_id, policy_id=policy_id, status=status, limit=limit
        )
        return json.dumps(res, ensure_ascii=False)

    def search_negotiations(
        query: str = '',
        client_id: Optional[int] = None,
        pipeline_id: Optional[int] = None,
        stage_id: Optional[int] = None,
        status: Optional[str] = None,
        limit: int = 5
    ) -> str:
        '''
        Consulta oportunidades e negociações no funil de vendas (CRM) da corretora.
        Permite filtrar por título, cliente, pipeline, etapa e status (ex: OPEN, WON, LOST).
        '''
        res = search_negotiations_fn(
            tenant, user, trace_id,
            query=query, client_id=client_id, pipeline_id=pipeline_id,
            stage_id=stage_id, status=status, limit=limit
        )
        return json.dumps(res, ensure_ascii=False)

    def search_renewals(
        query: str = '',
        client_id: Optional[int] = None,
        status: Optional[str] = None,
        limit: int = 5
    ) -> str:
        '''
        Consulta processos de renovação de apólices da corretora.
        Permite filtrar por número da apólice anterior, cliente e status (ex: PENDING, IN_PROGRESS, RENEWED, LOST).
        '''
        res = search_renewals_fn(tenant, user, trace_id, query=query, client_id=client_id, status=status, limit=limit)
        return json.dumps(res, ensure_ascii=False)

    def search_commissions(
        query: str = '',
        agent_id: Optional[int] = None,
        producer_id: Optional[int] = None,
        status: Optional[str] = None,
        limit: int = 5
    ) -> str:
        '''
        Consulta comissões e repasses a produtores/agentes da corretora.
        Permite filtrar por apólice, cliente e status (ex: PENDING, CONFIRMED, RECEIVED).
        '''
        res = search_commissions_fn(
            tenant, user, trace_id,
            query=query, agent_id=agent_id, producer_id=producer_id, status=status, limit=limit
        )
        return json.dumps(res, ensure_ascii=False)

    def get_relationship_summary(client_id: int) -> str:
        '''
        Retorna uma visão 360 graus de todos os relacionamentos de um cliente na corretora:
        dados cadastrais, apólices ativas, propostas, sinistros, renovações e negociações CRM em andamento.
        '''
        res = get_relationship_summary_fn(tenant, user, trace_id, client_id=client_id)
        return json.dumps(res, ensure_ascii=False)

    def get_metrics(metric_group: str = 'all') -> str:
        '''
        Retorna indicadores agregados e métricas (KPIs) da corretora.
        metric_group pode ser: 'all', 'clients', 'proposals', 'policies', 'claims', 'renewals', 'commissions', 'crm'.
        '''
        res = get_metrics_fn(tenant, user, trace_id, metric_group=metric_group)
        return json.dumps(res, ensure_ascii=False)

    def get_authorized_attachment_metadata(entity_type: str, entity_id: int, limit: int = 5) -> str:
        '''
        Consulta metadados de arquivos e documentos anexados a uma entidade (ex: client, policy, claim).
        Retorna nome original, tipo MIME, tamanho em bytes e data de envio. Não expõe o conteúdo binário bruto.
        '''
        res = get_authorized_attachment_metadata_fn(
            tenant, user, trace_id, entity_type=entity_type, entity_id=entity_id, limit=limit
        )
        return json.dumps(res, ensure_ascii=False)

    tools = [
        StructuredTool.from_function(func=search_client, name='search_client'),
        StructuredTool.from_function(func=search_proposals, name='search_proposals'),
        StructuredTool.from_function(func=search_policies, name='search_policies'),
        StructuredTool.from_function(func=search_claims, name='search_claims'),
        StructuredTool.from_function(func=search_negotiations, name='search_negotiations'),
        StructuredTool.from_function(func=search_renewals, name='search_renewals'),
        StructuredTool.from_function(func=search_commissions, name='search_commissions'),
        StructuredTool.from_function(func=get_relationship_summary, name='get_relationship_summary'),
        StructuredTool.from_function(func=get_metrics, name='get_metrics'),
        StructuredTool.from_function(func=get_authorized_attachment_metadata, name='get_authorized_attachment_metadata'),
    ]

    return tools


def get_tool_by_name(tool_name: str, tenant: Tenant, user: CustomUser, trace_id: str = '') -> Optional[StructuredTool]:
    '''
    Retrieves a single StructuredTool instance by name.
    '''
    tools = get_agent_tools(tenant, user, trace_id)
    for t in tools:
        if t.name == tool_name:
            return t
    return None
