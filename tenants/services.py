'''
Dashboard and metric aggregation service for SCSI.
Implements high-performance queries, N+1 prevention, tenant caching, and RBAC scoping.
Follows PRD Sections 35.1, 35.2, 35.3, and Sprint 10 checklist.
'''

import logging
from datetime import date
from decimal import Decimal
from django.core.cache import cache
from django.db.models import Count, Q, Sum
from django.utils import timezone

from accounts.models import CustomUser
from claims.models import Claim, ClaimStatus
from clients.models import Client, PersonType
from commissions.models import Commission, CommissionSettlement, CommissionStatus, SettlementStatus
from crm.models import Negotiation, NegotiationStatus, Pipeline
from crm.services import CRMService
from insurance.models import (
    InsuranceBranch,
    Policy,
    PolicyStatus,
    Proposal,
    ProposalStatus,
    Renewal,
    RenewalStatus,
)
from insurers.models import Insurer
from tenants.models import TenantMembership, TenantMembershipRole

logger = logging.getLogger(__name__)


class DashboardService:
    '''
    Aggregates domain KPIs for clients, proposals, policies, claims, renewals, and commissions.
    Enforces tenant scoping, role-based visibility (Matrix 3.7), and Redis caching.
    '''

    CACHE_TTL_SECONDS = 300  # 5 minutes

    @classmethod
    def get_dashboard_data(cls, tenant, user, force_refresh: bool = False, membership=None) -> dict:
        '''
        Returns aggregated metrics for the dashboard, utilizing tenant-specific caching.
        '''
        if not tenant or not user:
            return {}

        role = None
        if membership:
            role = membership.role
        elif hasattr(user, 'tenant_membership') and user.tenant_membership:
            membership = user.tenant_membership
            role = membership.role
        else:
            role_cache_key = f'scsi:user_role:{tenant.id}:{user.id}'
            if not force_refresh:
                role = cache.get(role_cache_key)
            if role is None:
                m = user.tenant_memberships.filter(tenant=tenant, is_active=True).first()
                role = m.role if m else ''
                cache.set(role_cache_key, role, 3600)

        is_restricted = role in {TenantMembershipRole.AGENT, TenantMembershipRole.PRODUCER} and not user.is_superuser
        is_operational = role == TenantMembershipRole.OPERATIONAL and not user.is_superuser

        cache_key = f'scsi:dashboard:{tenant.id}:{user.id if is_restricted else role}'

        if not force_refresh:
            cached_data = cache.get(cache_key)
            if cached_data is not None:
                return cached_data

        now = timezone.now()
        start_of_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        today = now.date()

        # ----------------------------------------------------------------------
        # 1. Métricas de Clientes (PRD 35.1)
        # ----------------------------------------------------------------------
        clients_qs = Client.objects.filter(tenant=tenant)
        if is_restricted:
            clients_qs = clients_qs.filter(negotiations__producer=user).distinct()

        client_stats = clients_qs.aggregate(
            total=Count('id'),
            active=Count('id', filter=Q(is_active=True)),
            inactive=Count('id', filter=Q(is_active=False)),
            pf=Count('id', filter=Q(person_type=PersonType.INDIVIDUAL)),
            pj=Count('id', filter=Q(person_type=PersonType.COMPANY)),
            new_this_month=Count('id', filter=Q(created_at__gte=start_of_month)),
        )

        # ----------------------------------------------------------------------
        # 2. Métricas de Propostas (PRD 35.1)
        # ----------------------------------------------------------------------
        proposals_qs = Proposal.objects.filter(tenant=tenant)
        if is_restricted:
            proposals_qs = proposals_qs.filter(client__negotiations__producer=user).distinct()

        proposal_stats = proposals_qs.aggregate(
            total=Count('id'),
            new_this_month=Count('id', filter=Q(issued_at__gte=start_of_month.date())),
            converted=Count('id', filter=Q(status=ProposalStatus.CONVERTED)),
            open_pipeline=Count('id', filter=Q(status__in=[ProposalStatus.DRAFT, ProposalStatus.SUBMITTED, ProposalStatus.QUOTED, ProposalStatus.ACCEPTED])),
            open_premium_sum=Sum('premium_amount', filter=Q(status__in=[ProposalStatus.QUOTED, ProposalStatus.ACCEPTED])),
        )
        total_proposals = proposal_stats['total'] or 0
        converted_proposals = proposal_stats['converted'] or 0
        conversion_rate = round((converted_proposals / total_proposals * 100), 1) if total_proposals > 0 else 0.0

        # Proposal status breakdown (1 query)
        proposal_status_counts = dict(
            proposals_qs.values('status').annotate(count=Count('id')).values_list('status', 'count')
        )

        # ----------------------------------------------------------------------
        # 3. Métricas de Apólices (PRD 35.1)
        # ----------------------------------------------------------------------
        policies_qs = Policy.objects.filter(tenant=tenant)
        if is_restricted:
            policies_qs = policies_qs.filter(
                Q(commissions__producer__user=user) | Q(commissions__agent__user=user)
            ).distinct()

        policy_stats = policies_qs.aggregate(
            total=Count('id'),
            active=Count('id', filter=Q(status=PolicyStatus.ACTIVE)),
            cancelled=Count('id', filter=Q(status=PolicyStatus.CANCELLED)),
            expired=Count('id', filter=Q(status=PolicyStatus.EXPIRED)),
            total_premium=Sum('premium_amount', filter=Q(status=PolicyStatus.ACTIVE)),
            total_commission=Sum('commission_amount', filter=Q(status=PolicyStatus.ACTIVE)),
        )

        # Top Seguradoras por Prêmio (PRD 35.1) - 1 query
        top_insurers = list(
            policies_qs.filter(status=PolicyStatus.ACTIVE)
            .values('insurer__name')
            .annotate(
                total_premium=Sum('premium_amount'),
                policy_count=Count('id')
            )
            .order_by('-total_premium')[:5]
        )

        # Top Ramos por Prêmio (PRD 35.1) - 1 query
        top_branches = list(
            policies_qs.filter(status=PolicyStatus.ACTIVE)
            .values('branch__name')
            .annotate(
                total_premium=Sum('premium_amount'),
                policy_count=Count('id')
            )
            .order_by('-total_premium')[:5]
        )

        # ----------------------------------------------------------------------
        # 4. Métricas de Sinistros (PRD 35.1)
        # ----------------------------------------------------------------------
        claims_qs = Claim.objects.filter(tenant=tenant)
        if is_restricted:
            claims_qs = claims_qs.filter(
                Q(policy__commissions__producer__user=user) | Q(policy__commissions__agent__user=user)
            ).distinct()

        claim_stats = claims_qs.aggregate(
            total=Count('id'),
            open_count=Count('id', filter=Q(status__in=[ClaimStatus.OPEN, ClaimStatus.UNDER_REVIEW])),
            approved_count=Count('id', filter=Q(status=ClaimStatus.APPROVED)),
            paid_count=Count('id', filter=Q(status=ClaimStatus.PAID)),
            rejected_count=Count('id', filter=Q(status=ClaimStatus.REJECTED)),
            total_amount=Sum('amount'),
            open_amount=Sum('amount', filter=Q(status__in=[ClaimStatus.OPEN, ClaimStatus.UNDER_REVIEW])),
        )
        total_active_premium = policy_stats['total_premium'] or Decimal('0.00')
        total_claims_amount = claim_stats['total_amount'] or Decimal('0.00')
        sinistrality_rate = (
            round((total_claims_amount / total_active_premium * 100), 1)
            if total_active_premium > 0
            else 0.0
        )

        # ----------------------------------------------------------------------
        # 5. Métricas de Renovações (PRD 35.1)
        # ----------------------------------------------------------------------
        renewals_qs = Renewal.objects.filter(tenant=tenant)
        if is_restricted:
            renewals_qs = renewals_qs.filter(owner_user=user).distinct()

        in_30_days = today + timezone.timedelta(days=30)
        in_60_days = today + timezone.timedelta(days=60)

        renewal_stats = renewals_qs.aggregate(
            total=Count('id'),
            pending_30=Count('id', filter=Q(target_date__range=[today, in_30_days], status__in=[RenewalStatus.PENDING, RenewalStatus.IN_NEGOTIATION, RenewalStatus.PROPOSAL_SENT])),
            pending_60=Count('id', filter=Q(target_date__range=[today, in_60_days], status__in=[RenewalStatus.PENDING, RenewalStatus.IN_NEGOTIATION, RenewalStatus.PROPOSAL_SENT])),
            overdue=Count('id', filter=Q(target_date__lt=today, status__in=[RenewalStatus.PENDING, RenewalStatus.IN_NEGOTIATION, RenewalStatus.PROPOSAL_SENT])),
            renewed=Count('id', filter=Q(status=RenewalStatus.RENEWED)),
        )
        total_renewals = renewal_stats['total'] or 0
        renewed_count = renewal_stats['renewed'] or 0
        renewal_retention_rate = round((renewed_count / total_renewals * 100), 1) if total_renewals > 0 else 0.0

        # ----------------------------------------------------------------------
        # 6. Métricas de Comissões & Repasses (PRD 35.1)
        # ----------------------------------------------------------------------
        commissions_qs = Commission.objects.filter(tenant=tenant)
        settlements_qs = CommissionSettlement.objects.filter(tenant=tenant)

        if is_restricted:
            commissions_qs = commissions_qs.filter(Q(producer__user=user) | Q(agent__user=user)).distinct()
            settlements_qs = settlements_qs.filter(Q(producer__user=user) | Q(agent__user=user)).distinct()

        commission_stats = commissions_qs.aggregate(
            total_amount=Sum('commission_amount'),
            received_amount=Sum('commission_amount', filter=Q(status=CommissionStatus.RECEIVED)),
            pending_amount=Sum('commission_amount', filter=Q(status__in=[CommissionStatus.PENDING, CommissionStatus.CONFIRMED])),
            total_count=Count('id'),
        )

        settlement_stats = settlements_qs.aggregate(
            pending_count=Count('id', filter=Q(status=SettlementStatus.PENDING)),
            pending_amount=Sum('settlement_amount', filter=Q(status=SettlementStatus.PENDING)),
            paid_count=Count('id', filter=Q(status=SettlementStatus.PAID)),
            paid_amount=Sum('settlement_amount', filter=Q(status=SettlementStatus.PAID)),
        )

        # Ranking Comercial de Produtores (visível apenas para OWNER, MANAGER, ADMIN)
        top_producers = []
        if not is_restricted and not is_operational:
            top_producers = list(
                Commission.objects.filter(tenant=tenant, producer__isnull=False)
                .values('producer__name')
                .annotate(
                    total_commission=Sum('commission_amount'),
                    total_premium=Sum('source_amount')
                )
                .order_by('-total_commission')[:5]
            )

        # ----------------------------------------------------------------------
        # 7. Funil de Vendas CRM (PRD 35.2)
        # ----------------------------------------------------------------------
        default_pipeline = (
            Pipeline.objects.filter(tenant=tenant, is_default=True).first()
            or Pipeline.objects.filter(tenant=tenant).first()
        )
        funnel_metrics = None
        if default_pipeline:
            funnel_metrics = CRMService.get_funnel_metrics(
                pipeline=default_pipeline,
                tenant=tenant,
                producer_filter=user if is_restricted else None
            )

        data = {
            'is_restricted': is_restricted,
            'is_operational': is_operational,
            'user_role': role,
            'client_stats': {
                'total': client_stats['total'] or 0,
                'active': client_stats['active'] or 0,
                'inactive': client_stats['inactive'] or 0,
                'pf': client_stats['pf'] or 0,
                'pj': client_stats['pj'] or 0,
                'new_this_month': client_stats['new_this_month'] or 0,
            },
            'proposal_stats': {
                'total': total_proposals,
                'new_this_month': proposal_stats['new_this_month'] or 0,
                'converted': converted_proposals,
                'open_pipeline': proposal_stats['open_pipeline'] or 0,
                'open_premium_sum': proposal_stats['open_premium_sum'] or Decimal('0.00'),
                'conversion_rate': conversion_rate,
                'status_counts': proposal_status_counts,
            },
            'policy_stats': {
                'total': policy_stats['total'] or 0,
                'active': policy_stats['active'] or 0,
                'cancelled': policy_stats['cancelled'] or 0,
                'expired': policy_stats['expired'] or 0,
                'total_premium': policy_stats['total_premium'] or Decimal('0.00'),
                'total_commission': policy_stats['total_commission'] or Decimal('0.00'),
                'top_insurers': top_insurers,
                'top_branches': top_branches,
            },
            'claim_stats': {
                'total': claim_stats['total'] or 0,
                'open_count': claim_stats['open_count'] or 0,
                'approved_count': claim_stats['approved_count'] or 0,
                'paid_count': claim_stats['paid_count'] or 0,
                'rejected_count': claim_stats['rejected_count'] or 0,
                'total_amount': total_claims_amount,
                'open_amount': claim_stats['open_amount'] or Decimal('0.00'),
                'sinistrality_rate': sinistrality_rate,
            },
            'renewal_stats': {
                'total': total_renewals,
                'pending_30': renewal_stats['pending_30'] or 0,
                'pending_60': renewal_stats['pending_60'] or 0,
                'overdue': renewal_stats['overdue'] or 0,
                'renewed': renewed_count,
                'retention_rate': renewal_retention_rate,
            },
            'commission_stats': {
                'total_amount': commission_stats['total_amount'] or Decimal('0.00'),
                'received_amount': commission_stats['received_amount'] or Decimal('0.00'),
                'pending_amount': commission_stats['pending_amount'] or Decimal('0.00'),
                'total_count': commission_stats['total_count'] or 0,
                'settlement_pending_count': settlement_stats['pending_count'] or 0,
                'settlement_pending_amount': settlement_stats['pending_amount'] or Decimal('0.00'),
                'settlement_paid_count': settlement_stats['paid_count'] or 0,
                'settlement_paid_amount': settlement_stats['paid_amount'] or Decimal('0.00'),
                'top_producers': top_producers,
            },
            'funnel_metrics': funnel_metrics,
            'default_pipeline': default_pipeline,
            'last_updated': now,
        }

        # Cache aggregated result
        cache.set(cache_key, data, cls.CACHE_TTL_SECONDS)
        return data
