'''
Domain service for CRM operations, negotiation stage transitions, drag & drop authorization,
and funnel metrics calculation (Sprint 6, PRD Sections 19.13 - 19.16, UC-04).
'''

from decimal import Decimal
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone

from crm.models import Negotiation, NegotiationMovement, NegotiationStatus, Pipeline, PipelineStage
from tenants.models import TenantMembershipRole


class CRMService:
    '''
    Business logic and authorization for CRM pipelines and negotiations.
    '''

    @staticmethod
    def validate_user_can_move_negotiation(user, tenant, negotiation):
        '''
        Validates whether the user is authorized to move this negotiation (PRD Section 17 & docs/permissions_matrix.md).
        - Superusers and tenant OWNER, MANAGER, ADMIN, OPERATIONAL: full authority.
        - AGENT, PRODUCER: can ONLY move negotiations assigned to them.
        '''
        if not user.is_authenticated:
            raise PermissionDenied('Usuário não autenticado.')

        if user.is_superuser:
            return True

        membership = user.tenant_memberships.filter(
            tenant=tenant,
            is_active=True,
            tenant__is_active=True
        ).first()

        if not membership:
            raise PermissionDenied('Usuário não possui vínculo ativo com esta corretora.')

        # Global tenant roles
        if membership.role in [
            TenantMembershipRole.OWNER,
            TenantMembershipRole.MANAGER,
            TenantMembershipRole.ADMIN,
            TenantMembershipRole.OPERATIONAL,
        ]:
            return True

        # Producer / Agent scoped roles: must be the assigned producer
        if membership.role in [TenantMembershipRole.AGENT, TenantMembershipRole.PRODUCER]:
            if negotiation.producer_id == user.id:
                return True
            raise PermissionDenied(
                'Permissão negada: corretores e produtores só podem movimentar suas próprias negociações.'
            )

        raise PermissionDenied('Papel de usuário sem permissão para movimentação no CRM.')

    @classmethod
    @transaction.atomic
    def move_negotiation(cls, negotiation_id, to_stage_id, user, tenant):
        '''
        Atomically move a negotiation from one stage to another.
        Enforces authorization, creates NegotiationMovement audit record, and updates negotiation status.
        '''
        # Retrieve negotiation strictly scoped to tenant
        negotiation = Negotiation.objects.select_for_update().get(pk=negotiation_id, tenant=tenant)

        # Validate authorization
        cls.validate_user_can_move_negotiation(user, tenant, negotiation)

        # Retrieve destination stage
        to_stage = PipelineStage.objects.get(pk=to_stage_id, pipeline__tenant=tenant, is_active=True)

        if to_stage.pipeline_id != negotiation.pipeline_id:
            raise ValidationError('A etapa de destino não pertence ao mesmo pipeline da negociação.')

        from_stage = negotiation.stage
        if from_stage.id == to_stage.id:
            # Same stage, no-op
            return negotiation, None

        # Create movement audit record
        movement = NegotiationMovement.objects.create(
            tenant=tenant,
            negotiation=negotiation,
            from_stage=from_stage,
            to_stage=to_stage,
            moved_by=user if user.is_authenticated else None,
            moved_at=timezone.now()
        )

        # Update negotiation stage
        negotiation.stage = to_stage

        # Automatic status update if moved to a closed stage
        if to_stage.is_closed:
            stage_name_lower = to_stage.name.lower()
            if any(term in stage_name_lower for term in ['ganh', 'fechad', 'convertid', 'emitid']):
                negotiation.status = NegotiationStatus.WON
            elif any(term in stage_name_lower for term in ['perdid', 'recusad', 'cancelad']):
                negotiation.status = NegotiationStatus.LOST
        elif negotiation.status in [NegotiationStatus.WON, NegotiationStatus.LOST]:
            # If moved back to an active non-closed stage, reopen it
            negotiation.status = NegotiationStatus.OPEN

        negotiation.save()
        return negotiation, movement

    @staticmethod
    def get_funnel_metrics(pipeline, tenant, user_filter=None, producer_filter=None):
        '''
        Calculates funnel metrics and KPIs for a given pipeline (RF-16, RF-21, Sprint 6).
        Optimized with aggregate and group-by to prevent N+1 queries.
        '''
        if not pipeline:
            return {
                'stages': [],
                'total_count': 0,
                'total_negotiations': 0,
                'total_value': Decimal('0.00'),
                'active_count': 0,
                'active_value': Decimal('0.00'),
                'won_count': 0,
                'won_value': Decimal('0.00'),
                'lost_count': 0,
                'win_rate': 0.0,
            }

        negotiations_qs = Negotiation.objects.filter(tenant=tenant, pipeline=pipeline)
        effective_filter = user_filter or producer_filter
        if effective_filter:
            negotiations_qs = negotiations_qs.filter(producer=effective_filter)

        stages = list(pipeline.stages.filter(is_active=True).order_by('order'))

        # Single aggregated query for overall pipeline stats
        overall_stats = negotiations_qs.aggregate(
            total_count=Count('id'),
            total_value=Sum('value_amount'),
            active_count=Count('id', filter=Q(status=NegotiationStatus.OPEN)),
            active_value=Sum('value_amount', filter=Q(status=NegotiationStatus.OPEN)),
            won_count=Count('id', filter=Q(status=NegotiationStatus.WON)),
            won_value=Sum('value_amount', filter=Q(status=NegotiationStatus.WON)),
            lost_count=Count('id', filter=Q(status=NegotiationStatus.LOST)),
        )

        total_count = overall_stats['total_count'] or 0
        total_value = overall_stats['total_value'] or Decimal('0.00')
        active_count = overall_stats['active_count'] or 0
        active_value = overall_stats['active_value'] or Decimal('0.00')
        won_count = overall_stats['won_count'] or 0
        won_value = overall_stats['won_value'] or Decimal('0.00')
        lost_count = overall_stats['lost_count'] or 0

        closed_total = won_count + lost_count
        win_rate = round((won_count / closed_total * 100), 1) if closed_total > 0 else 0.0

        # Group-by query for stage counts and values: eliminates 2*N queries
        stage_aggregates = {
            row['stage_id']: row
            for row in negotiations_qs.values('stage_id').annotate(
                count=Count('id'),
                total_value=Sum('value_amount')
            )
        }

        stage_metrics = []
        for stage in stages:
            agg = stage_aggregates.get(stage.id, {})
            c = agg.get('count', 0)
            v = agg.get('total_value') or Decimal('0.00')
            pct = round((c / total_count * 100), 1) if total_count > 0 else 0.0
            stage_metrics.append({
                'stage': stage,
                'name': stage.name,
                'color': stage.color,
                'count': c,
                'value': v,
                'percentage': pct,
            })

        return {
            'stages': stage_metrics,
            'total_count': total_count,
            'total_negotiations': total_count,
            'total_value': total_value,
            'active_count': active_count,
            'active_value': active_value,
            'won_count': won_count,
            'won_value': won_value,
            'lost_count': lost_count,
            'win_rate': win_rate,
        }
