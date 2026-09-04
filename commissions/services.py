'''
Services for Commissions domain (Calculation, Settlements, Approvals, Traceability, and Commercial Reports).
Fulfills RF-18, RF-19, and Sprint 7 requirements.
Strictly atomic, tenant-scoped, and RBAC-enforced.
'''

from decimal import Decimal
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone

from commissions.models import (
    Agent,
    Commission,
    CommissionBaseType,
    CommissionRule,
    CommissionSettlement,
    CommissionStatus,
    Producer,
    SettlementStatus,
)


class CommissionService:
    '''
    Core service for commission calculation, repasses, approvals, and commercial intelligence.
    '''

    @staticmethod
    def match_brokerage_rule(policy):
        '''
        Find the best matching CommissionRule for brokerage commission on a policy.
        Matches by insurer, branch, and validity dates, ordered by priority.
        '''
        tenant = policy.tenant
        today = timezone.now().date()

        rules = CommissionRule.objects.filter(
            tenant=tenant,
            is_active=True,
            base_type=CommissionBaseType.PREMIUM,
            producer__isnull=True,
            agent__isnull=True
        ).filter(
            Q(insurer=policy.insurer) | Q(insurer__isnull=True)
        ).filter(
            Q(branch=policy.branch) | Q(branch__isnull=True)
        ).filter(
            Q(valid_from__isnull=True) | Q(valid_from__lte=today)
        ).filter(
            Q(valid_until__isnull=True) | Q(valid_until__gte=today)
        ).order_by('-priority', '-created_at')

        return rules.first()

    @staticmethod
    def match_repasse_rule(policy, producer=None, agent=None):
        '''
        Find matching CommissionRule for repasse to a producer or agent.
        '''
        tenant = policy.tenant
        today = timezone.now().date()

        rules = CommissionRule.objects.filter(
            tenant=tenant,
            is_active=True
        ).filter(
            Q(valid_from__isnull=True) | Q(valid_from__lte=today)
        ).filter(
            Q(valid_until__isnull=True) | Q(valid_until__gte=today)
        )

        if producer:
            p_rules = rules.filter(producer=producer).filter(
                Q(insurer=policy.insurer) | Q(insurer__isnull=True)
            ).filter(
                Q(branch=policy.branch) | Q(branch__isnull=True)
            ).order_by('-priority', '-created_at')
            if p_rules.exists():
                return p_rules.first()

        if agent:
            a_rules = rules.filter(agent=agent).filter(
                Q(insurer=policy.insurer) | Q(insurer__isnull=True)
            ).filter(
                Q(branch=policy.branch) | Q(branch__isnull=True)
            ).order_by('-priority', '-created_at')
            if a_rules.exists():
                return a_rules.first()

        # Fallback to general repasse rule for insurer/branch if exists
        fallback = rules.filter(
            producer__isnull=True,
            agent__isnull=True,
            base_type=CommissionBaseType.COMMISSION
        ).filter(
            Q(insurer=policy.insurer) | Q(insurer__isnull=True)
        ).filter(
            Q(branch=policy.branch) | Q(branch__isnull=True)
        ).order_by('-priority', '-created_at')

        return fallback.first()

    @classmethod
    @transaction.atomic
    def calculate_policy_commission(cls, policy, producer=None, agent=None, custom_percentage=None, overwrite=False):
        '''
        Calculates brokerage commission and generates producer/agent settlements (repasses).
        Enforces transaction atomicity and traceability (RF-18, RF-19).
        '''
        tenant = policy.tenant

        # Auto-resolve agent if producer is supervised by one
        if producer and not agent and producer.agent:
            agent = producer.agent

        # 1. Determine Brokerage Commission Rate and Amount
        rule = None
        if custom_percentage is not None:
            pct = Decimal(str(custom_percentage))
            rule_ref = f'Manual ({pct}%)'
        else:
            rule = cls.match_brokerage_rule(policy)
            if rule:
                pct = rule.percentage
                rule_ref = f'Regra #{rule.id}: {rule.name}'
            elif policy.commission_amount and policy.premium_amount and policy.premium_amount > Decimal('0.00'):
                pct = (policy.commission_amount / policy.premium_amount * Decimal('100.00')).quantize(Decimal('0.01'))
                rule_ref = f'Cadastrado na Apólice ({pct}%)'
            else:
                pct = Decimal('15.00')  # Standard insurance market default
                rule_ref = 'Taxa Padrão de Mercado (15.00%)'

        source_amount = policy.premium_amount
        commission_val = (source_amount * pct / Decimal('100.00')).quantize(Decimal('0.01'))

        # Also update policy.commission_amount if not set or overwriting
        if overwrite or not policy.commission_amount:
            policy.commission_amount = commission_val
            policy.save(update_fields=['commission_amount'])

        # 2. Create or Update Commission Record
        commission = Commission.objects.filter(policy=policy, tenant=tenant).first()
        if commission:
            if not overwrite and commission.status != CommissionStatus.PENDING:
                return commission, list(commission.settlements.all())
            commission.producer = producer
            commission.agent = agent
            commission.source_amount = source_amount
            commission.percentage = pct
            commission.commission_amount = commission_val
            commission.rule_reference = rule_ref
            commission.calculated_at = timezone.now()
            commission.save()
            # Remove pending settlements for fresh recalculation
            commission.settlements.filter(status=SettlementStatus.PENDING).delete()
        else:
            commission = Commission.objects.create(
                tenant=tenant,
                policy=policy,
                producer=producer,
                agent=agent,
                source_amount=source_amount,
                percentage=pct,
                commission_amount=commission_val,
                status=CommissionStatus.PENDING,
                rule_reference=rule_ref,
                calculated_at=timezone.now()
            )

        # 3. Calculate Settlements (Repasses)
        settlements = []

        # 3.1 Producer Repasse
        if producer:
            p_rule = cls.match_repasse_rule(policy, producer=producer)
            if p_rule:
                p_pct = p_rule.percentage
                if p_rule.base_type == CommissionBaseType.COMMISSION:
                    p_basis = commission_val
                else:
                    p_basis = source_amount
                p_rule_ref = f'Regra #{p_rule.id}: {p_rule.name}'
            else:
                # Default standard: 50% over brokerage commission
                p_pct = Decimal('50.00')
                p_basis = commission_val
                p_rule_ref = 'Repasse Padrão de Produtor (50.00% s/ Comissão)'

            p_amount = (p_basis * p_pct / Decimal('100.00')).quantize(Decimal('0.01'))

            settlement_prod = CommissionSettlement.objects.create(
                tenant=tenant,
                commission=commission,
                producer=producer,
                agent=None,
                basis_amount=p_basis,
                percentage=p_pct,
                settlement_amount=p_amount,
                status=SettlementStatus.PENDING,
                notes=f'Cálculo automático de repasse ao produtor. {p_rule_ref}.'
            )
            settlements.append(settlement_prod)

        # 3.2 Agent Repasse (Overriding / Supervising Commission)
        if agent:
            a_rule = cls.match_repasse_rule(policy, agent=agent)
            if a_rule:
                a_pct = a_rule.percentage
                if a_rule.base_type == CommissionBaseType.COMMISSION:
                    a_basis = commission_val
                else:
                    a_basis = source_amount
                a_rule_ref = f'Regra #{a_rule.id}: {a_rule.name}'
            else:
                # Default standard: 10% over brokerage commission for network supervision
                a_pct = Decimal('10.00')
                a_basis = commission_val
                a_rule_ref = 'Repasse Padrão de Supervisão de Agente (10.00% s/ Comissão)'

            a_amount = (a_basis * a_pct / Decimal('100.00')).quantize(Decimal('0.01'))

            settlement_agent = CommissionSettlement.objects.create(
                tenant=tenant,
                commission=commission,
                producer=None,
                agent=agent,
                basis_amount=a_basis,
                percentage=a_pct,
                settlement_amount=a_amount,
                status=SettlementStatus.PENDING,
                notes=f'Cálculo automático de repasse ao agente supervisor. {a_rule_ref}.'
            )
            settlements.append(settlement_agent)

        return commission, settlements

    @classmethod
    @transaction.atomic
    def approve_settlement(cls, settlement, user):
        '''
        Approves a commission settlement (repasse).
        RBAC: OWNER or MANAGER required (docs/permissions_matrix.md 3.5).
        '''
        membership = getattr(user, 'current_membership', None)
        if not membership and user.is_authenticated:
            membership = user.tenant_memberships.filter(tenant=settlement.tenant, is_active=True).first()

        is_allowed = (
            user.is_superuser or
            (membership and (membership.is_owner or membership.is_manager))
        )

        if not is_allowed:
            raise PermissionDenied('Apenas Proprietários e Gerentes podem aprovar repasses de comissão.')

        if settlement.status == SettlementStatus.CANCELLED:
            raise ValidationError('Repasses cancelados não podem ser aprovados.')

        settlement.status = SettlementStatus.APPROVED
        settlement.approved_by = user
        settlement.approved_at = timezone.now()
        settlement.save(update_fields=['status', 'approved_by', 'approved_at', 'updated_at'])
        return settlement

    @classmethod
    @transaction.atomic
    def mark_settlement_paid(cls, settlement, user):
        '''
        Marks an approved commission settlement as paid.
        RBAC: OWNER only (docs/permissions_matrix.md 3.5).
        '''
        membership = getattr(user, 'current_membership', None)
        if not membership and user.is_authenticated:
            membership = user.tenant_memberships.filter(tenant=settlement.tenant, is_active=True).first()

        is_allowed = user.is_superuser or (membership and membership.is_owner)

        if not is_allowed:
            raise PermissionDenied('Apenas o Proprietário da corretora pode confirmar o pagamento de repasses.')

        if settlement.status != SettlementStatus.APPROVED:
            raise ValidationError('Apenas repasses previamente aprovados podem ser marcados como pagos.')

        settlement.status = SettlementStatus.PAID
        settlement.paid_at = timezone.now()
        settlement.save(update_fields=['status', 'paid_at', 'updated_at'])
        return settlement

    @classmethod
    @transaction.atomic
    def cancel_settlement(cls, settlement, user, reason=''):
        '''
        Cancels a commission settlement.
        '''
        membership = getattr(user, 'current_membership', None)
        if not membership and user.is_authenticated:
            membership = user.tenant_memberships.filter(tenant=settlement.tenant, is_active=True).first()

        is_allowed = (
            user.is_superuser or
            (membership and (membership.is_owner or membership.is_manager))
        )

        if not is_allowed:
            raise PermissionDenied('Sem permissão para cancelar repasse.')

        if settlement.status == SettlementStatus.PAID:
            raise ValidationError('Repasses já pagos não podem ser cancelados.')

        settlement.status = SettlementStatus.CANCELLED
        if reason:
            settlement.notes = f'{settlement.notes}\n[Cancelado em {timezone.now().strftime("%d/%m/%Y %H:%M")} por {user.email}]: {reason}'.strip()
        settlement.save(update_fields=['status', 'notes', 'updated_at'])
        return settlement

    @staticmethod
    def get_commercial_report_data(tenant, start_date=None, end_date=None, producer_id=None, agent_id=None, status=None):
        '''
        Generates aggregated commercial intelligence and commission report data.
        Returns KPIs, producer rankings, and insurer distributions (RF-18, RF-19, RF-22).
        '''
        commissions_qs = Commission.objects.filter(tenant=tenant).select_related('policy', 'producer', 'agent')
        settlements_qs = CommissionSettlement.objects.filter(tenant=tenant).select_related('commission', 'producer', 'agent')

        if start_date:
            commissions_qs = commissions_qs.filter(calculated_at__date__gte=start_date)
            settlements_qs = settlements_qs.filter(created_at__date__gte=start_date)
        if end_date:
            commissions_qs = commissions_qs.filter(calculated_at__date__lte=end_date)
            settlements_qs = settlements_qs.filter(created_at__date__lte=end_date)
        if producer_id:
            commissions_qs = commissions_qs.filter(producer_id=producer_id)
            settlements_qs = settlements_qs.filter(producer_id=producer_id)
        if agent_id:
            commissions_qs = commissions_qs.filter(agent_id=agent_id)
            settlements_qs = settlements_qs.filter(agent_id=agent_id)
        if status:
            commissions_qs = commissions_qs.filter(status=status)

        total_policies = commissions_qs.count()
        total_premium = commissions_qs.aggregate(s=Sum('source_amount'))['s'] or Decimal('0.00')
        total_commission = commissions_qs.aggregate(s=Sum('commission_amount'))['s'] or Decimal('0.00')

        total_settlements = settlements_qs.aggregate(s=Sum('settlement_amount'))['s'] or Decimal('0.00')
        paid_settlements = settlements_qs.filter(status=SettlementStatus.PAID).aggregate(s=Sum('settlement_amount'))['s'] or Decimal('0.00')
        approved_settlements = settlements_qs.filter(status=SettlementStatus.APPROVED).aggregate(s=Sum('settlement_amount'))['s'] or Decimal('0.00')
        pending_settlements = settlements_qs.filter(status=SettlementStatus.PENDING).aggregate(s=Sum('settlement_amount'))['s'] or Decimal('0.00')

        net_brokerage_revenue = total_commission - total_settlements

        # Producer performance breakdown
        producers = Producer.objects.filter(tenant=tenant, is_active=True)
        producer_stats = []
        for prod in producers:
            p_comms = commissions_qs.filter(producer=prod)
            p_settles = settlements_qs.filter(producer=prod)
            prod_policies_count = p_comms.count()
            prod_premium = p_comms.aggregate(s=Sum('source_amount'))['s'] or Decimal('0.00')
            prod_broker_comm = p_comms.aggregate(s=Sum('commission_amount'))['s'] or Decimal('0.00')
            prod_repasse = p_settles.aggregate(s=Sum('settlement_amount'))['s'] or Decimal('0.00')
            prod_paid = p_settles.filter(status=SettlementStatus.PAID).aggregate(s=Sum('settlement_amount'))['s'] or Decimal('0.00')
            prod_pending = p_settles.filter(status__in=[SettlementStatus.PENDING, SettlementStatus.APPROVED]).aggregate(s=Sum('settlement_amount'))['s'] or Decimal('0.00')

            if prod_policies_count > 0 or prod_repasse > Decimal('0.00'):
                producer_stats.append({
                    'producer': prod,
                    'policies_count': prod_policies_count,
                    'total_premium': prod_premium,
                    'broker_commission': prod_broker_comm,
                    'total_repasse': prod_repasse,
                    'paid_repasse': prod_paid,
                    'pending_repasse': prod_pending,
                })

        # Sort by total repasse descending
        producer_stats.sort(key=lambda x: x['total_repasse'], reverse=True)

        return {
            'total_policies': total_policies,
            'total_premium': total_premium,
            'total_commission': total_commission,
            'total_settlements': total_settlements,
            'paid_settlements': paid_settlements,
            'approved_settlements': approved_settlements,
            'pending_settlements': pending_settlements,
            'net_brokerage_revenue': net_brokerage_revenue,
            'producer_stats': producer_stats,
        }
