'''
Comprehensive unit and integration tests for Tenants app and Dashboard subsystem.
Covers Sprint 10 requirements:
- Client metrics (total, active, inactive, PF, PJ, new this month)
- Proposal metrics (new, status counts, conversion rate, pipeline value)
- Policy metrics (active, total premium, total commission, top insurers, top branches)
- Claim metrics (open, approved, paid, rejected, total indemnity, sinistrality rate)
- Renewal metrics (pending 30/60 days, overdue, renewed, retention rate)
- Commission & Settlement metrics (received, pending, repasses, top producers)
- CRM Funnel metrics integration (stages, win rate, stage conversion)
- Performance and N+1 query review (assertNumQueries bounded queries)
- Tenant-scoped caching and cache-invalidation with ?refresh=1
- Multi-tenant isolation (AC-12: Tenant A never sees Tenant B data)
- RBAC permissions matrix scoping (OWNER, AGENT, OPERATIONAL)
- TenantDashboardView HTTP rendering and Onboarding flow
'''

from datetime import date, timedelta
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import CustomUser
from claims.models import Claim, ClaimStatus
from clients.models import Client, PersonType
from commissions.models import (
    Agent,
    Commission,
    CommissionBaseType,
    CommissionSettlement,
    CommissionStatus,
    Producer,
    SettlementStatus,
)
from crm.models import Negotiation, NegotiationMovement, NegotiationStatus, Pipeline, PipelineStage
from crm.services import CRMService
from insurance.models import (
    CoveredItem,
    InsuranceBranch,
    Policy,
    PolicyStatus,
    Proposal,
    ProposalStatus,
    Renewal,
    RenewalStatus,
)
from insurers.models import Insurer
from tenants.models import Tenant, TenantMembership, TenantMembershipRole, TenantPlan
from tenants.forms import TenantOnboardingForm
from tenants.services import DashboardService
from tenants.validators import format_cnpj, is_valid_cnpj, validate_cnpj, validate_legal_name

User = get_user_model()


@override_settings(CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}})
class DashboardSubsystemTestCase(TestCase):
    '''
    Test suite for DashboardService KPIs, caching, multi-tenancy, and view rendering.
    '''

    @classmethod
    def setUpTestData(cls):
        # 1. Tenant Alpha
        cls.tenant_a = Tenant.objects.create(
            name='Alpha Seguros',
            legal_name='Alpha Corretora de Seguros Ltda',
            tax_id='11111111000101',
            slug='alpha-seguros',
            plan=TenantPlan.ENTERPRISE,
            is_active=True
        )

        # 2. Tenant Beta (for cross-tenant leakage testing)
        cls.tenant_b = Tenant.objects.create(
            name='Beta Seguros',
            legal_name='Beta Corretora de Seguros Ltda',
            tax_id='22222222000102',
            slug='beta-seguros',
            plan=TenantPlan.PRO,
            is_active=True
        )

        # Users for Tenant Alpha
        cls.owner_a = User.objects.create_user(
            email='owner@alpha.com.br',
            password='Password123!',
            first_name='Carlos',
            last_name='Diretor'
        )
        TenantMembership.objects.create(
            tenant=cls.tenant_a,
            user=cls.owner_a,
            role=TenantMembershipRole.OWNER,
            is_active=True
        )

        cls.agent_user_a = User.objects.create_user(
            email='corretor@alpha.com.br',
            password='Password123!',
            first_name='Marcos',
            last_name='Agente'
        )
        TenantMembership.objects.create(
            tenant=cls.tenant_a,
            user=cls.agent_user_a,
            role=TenantMembershipRole.AGENT,
            is_active=True
        )

        cls.operational_user_a = User.objects.create_user(
            email='operador@alpha.com.br',
            password='Password123!',
            first_name='Ana',
            last_name='Operações'
        )
        TenantMembership.objects.create(
            tenant=cls.tenant_a,
            user=cls.operational_user_a,
            role=TenantMembershipRole.OPERATIONAL,
            is_active=True
        )

        # Users for Tenant Beta
        cls.owner_b = User.objects.create_user(
            email='owner@beta.com.br',
            password='Password123!',
            first_name='Bruno',
            last_name='Beta'
        )
        TenantMembership.objects.create(
            tenant=cls.tenant_b,
            user=cls.owner_b,
            role=TenantMembershipRole.OWNER,
            is_active=True
        )

        # Insurers & Branches for Tenant Alpha
        cls.insurer_porto = Insurer.objects.create(
            tenant=cls.tenant_a,
            name='Porto Seguro',
            tax_id='61198164000160',
            code='05886'
        )
        cls.insurer_bradesco = Insurer.objects.create(
            tenant=cls.tenant_a,
            name='Bradesco Seguros',
            tax_id='51990695000137',
            code='05312'
        )

        cls.branch_auto = InsuranceBranch.objects.create(
            tenant=cls.tenant_a,
            name='Automóvel',
            code='0531'
        )
        cls.branch_life = InsuranceBranch.objects.create(
            tenant=cls.tenant_a,
            name='Vida Individual',
            code='0993'
        )

        # Insurer & Branch for Tenant Beta
        cls.insurer_beta = Insurer.objects.create(
            tenant=cls.tenant_b,
            name='SulAmérica Seguros',
            tax_id='33041062000109'
        )
        cls.branch_beta = InsuranceBranch.objects.create(
            tenant=cls.tenant_b,
            name='Saúde Empresarial'
        )

        # Producer in Tenant Alpha
        cls.producer_a = Producer.objects.create(
            tenant=cls.tenant_a,
            user=cls.agent_user_a,
            name='Marcos Corretor Autônomo',
            tax_id='12345678901',
            email='marcos@alpha.com.br',
            is_active=True
        )

        # Producer in Tenant Beta
        cls.producer_b = Producer.objects.create(
            tenant=cls.tenant_b,
            user=cls.owner_b,
            name='Bruno Beta Corretor',
            tax_id='98765432100',
            email='bruno@beta.com.br',
            is_active=True
        )

        # Clients in Tenant Alpha: 2 PF (1 active, 1 inactive), 2 PJ (both active)
        cls.client_pf1 = Client.objects.create(
            tenant=cls.tenant_a,
            person_type=PersonType.INDIVIDUAL,
            name='Lucas Cliente PF Ativo',
            tax_id='34567890123',
            email='lucas.pf@gmail.com',
            is_active=True
        )
        cls.client_pf2 = Client.objects.create(
            tenant=cls.tenant_a,
            person_type=PersonType.INDIVIDUAL,
            name='Mariana Cliente PF Inativo',
            tax_id='45678901234',
            email='mariana.pf@gmail.com',
            is_active=False
        )
        cls.client_pj1 = Client.objects.create(
            tenant=cls.tenant_a,
            person_type=PersonType.COMPANY,
            name='Tech Solutions PJ Ltda',
            tax_id='12345678000199',
            email='contato@techsolutions.com',
            is_active=True
        )
        cls.client_pj2 = Client.objects.create(
            tenant=cls.tenant_a,
            person_type=PersonType.COMPANY,
            name='Comércio Alimentos PJ Ltda',
            tax_id='98765432000188',
            email='fiscal@comercio.com',
            is_active=True
        )

        # Client in Tenant Beta (should never leak to Tenant Alpha metrics)
        cls.client_beta = Client.objects.create(
            tenant=cls.tenant_b,
            person_type=PersonType.INDIVIDUAL,
            name='Cliente Beta Secreto',
            tax_id='88888888888',
            email='beta@cliente.com',
            is_active=True
        )

        # Proposals in Tenant Alpha: 3 proposals (1 Draft, 1 Quoted, 1 Converted)
        cls.proposal1 = Proposal.objects.create(
            tenant=cls.tenant_a,
            client=cls.client_pf1,
            insurer=cls.insurer_porto,
            branch=cls.branch_auto,
            number='PROP-001',
            status=ProposalStatus.DRAFT,
            premium_amount=Decimal('1500.00'),
            insured_amount=Decimal('50000.00')
        )
        cls.proposal2 = Proposal.objects.create(
            tenant=cls.tenant_a,
            client=cls.client_pj1,
            insurer=cls.insurer_bradesco,
            branch=cls.branch_life,
            number='PROP-002',
            status=ProposalStatus.QUOTED,
            premium_amount=Decimal('3500.00'),
            insured_amount=Decimal('100000.00')
        )
        cls.proposal3 = Proposal.objects.create(
            tenant=cls.tenant_a,
            client=cls.client_pj2,
            insurer=cls.insurer_porto,
            branch=cls.branch_auto,
            number='PROP-003',
            status=ProposalStatus.CONVERTED,
            premium_amount=Decimal('5000.00'),
            insured_amount=Decimal('80000.00')
        )

        # Proposal in Tenant Beta
        cls.proposal_beta = Proposal.objects.create(
            tenant=cls.tenant_b,
            client=cls.client_beta,
            insurer=cls.insurer_beta,
            branch=cls.branch_beta,
            number='PROP-BETA-01',
            status=ProposalStatus.CONVERTED,
            premium_amount=Decimal('10000.00'),
            insured_amount=Decimal('200000.00')
        )

        # Policies in Tenant Alpha: 2 ACTIVE, 1 CANCELLED
        today = timezone.now().date()
        cls.policy_active1 = Policy.objects.create(
            tenant=cls.tenant_a,
            client=cls.client_pf1,
            insurer=cls.insurer_porto,
            branch=cls.branch_auto,
            source_proposal=cls.proposal3,
            policy_number='POL-001-PORTO',
            status=PolicyStatus.ACTIVE,
            start_date=today - timedelta(days=60),
            end_date=today + timedelta(days=305),
            premium_amount=Decimal('5000.00'),
            commission_amount=Decimal('500.00')
        )
        cls.policy_active2 = Policy.objects.create(
            tenant=cls.tenant_a,
            client=cls.client_pj1,
            insurer=cls.insurer_bradesco,
            branch=cls.branch_life,
            policy_number='POL-002-BRAD',
            status=PolicyStatus.ACTIVE,
            start_date=today - timedelta(days=30),
            end_date=today + timedelta(days=335),
            premium_amount=Decimal('3000.00'),
            commission_amount=Decimal('300.00')
        )
        cls.policy_cancelled = Policy.objects.create(
            tenant=cls.tenant_a,
            client=cls.client_pj2,
            insurer=cls.insurer_porto,
            branch=cls.branch_auto,
            policy_number='POL-003-CANC',
            status=PolicyStatus.CANCELLED,
            start_date=today - timedelta(days=120),
            end_date=today - timedelta(days=10),
            premium_amount=Decimal('2000.00'),
            commission_amount=Decimal('200.00')
        )
        cls.policy_renewed = Policy.objects.create(
            tenant=cls.tenant_a,
            client=cls.client_pf1,
            insurer=cls.insurer_porto,
            branch=cls.branch_auto,
            policy_number='POL-004-REN',
            status=PolicyStatus.RENEWED,
            start_date=today - timedelta(days=365),
            end_date=today - timedelta(days=5),
            premium_amount=Decimal('4000.00'),
            commission_amount=Decimal('400.00')
        )

        # Policy in Tenant Beta
        cls.policy_beta = Policy.objects.create(
            tenant=cls.tenant_b,
            client=cls.client_beta,
            insurer=cls.insurer_beta,
            branch=cls.branch_beta,
            policy_number='POL-BETA-001',
            status=PolicyStatus.ACTIVE,
            start_date=today,
            end_date=today + timedelta(days=365),
            premium_amount=Decimal('25000.00'),
            commission_amount=Decimal('2500.00')
        )

        # Covered Items for Claims
        cls.item1 = CoveredItem.objects.create(
            tenant=cls.tenant_a,
            policy=cls.policy_active1,
            description='Honda Civic 2022'
        )
        cls.item2 = CoveredItem.objects.create(
            tenant=cls.tenant_a,
            policy=cls.policy_active2,
            description='Vida Coletiva Tech'
        )
        cls.item_beta = CoveredItem.objects.create(
            tenant=cls.tenant_b,
            policy=cls.policy_beta,
            description='Saúde Empresarial'
        )

        # Claims in Tenant Alpha: 1 Open, 1 Paid
        cls.claim_open = Claim.objects.create(
            tenant=cls.tenant_a,
            policy=cls.policy_active1,
            covered_item=cls.item1,
            claim_number='SIN-001',
            status=ClaimStatus.OPEN,
            event_date=today - timedelta(days=5),
            amount=Decimal('1500.00'),
            description='Colisão traseira no trânsito'
        )
        cls.claim_paid = Claim.objects.create(
            tenant=cls.tenant_a,
            policy=cls.policy_active2,
            covered_item=cls.item2,
            claim_number='SIN-002',
            status=ClaimStatus.PAID,
            event_date=today - timedelta(days=15),
            amount=Decimal('2500.00'),
            description='Reembolso despesas médicas'
        )

        # Claim in Tenant Beta
        cls.claim_beta = Claim.objects.create(
            tenant=cls.tenant_b,
            policy=cls.policy_beta,
            covered_item=cls.item_beta,
            claim_number='SIN-BETA-01',
            status=ClaimStatus.OPEN,
            event_date=today,
            amount=Decimal('50000.00'),
            description='Sinistro corporativo Beta'
        )

        # Renewals in Tenant Alpha:
        # 1 pending in 15 days, 1 pending in 45 days, 1 overdue, 1 renewed
        cls.renewal_30 = Renewal.objects.create(
            tenant=cls.tenant_a,
            policy=cls.policy_active1,
            target_date=today + timedelta(days=15),
            status=RenewalStatus.PENDING,
            owner_user=cls.agent_user_a
        )
        cls.renewal_60 = Renewal.objects.create(
            tenant=cls.tenant_a,
            policy=cls.policy_active2,
            target_date=today + timedelta(days=45),
            status=RenewalStatus.PROPOSAL_SENT,
            owner_user=cls.agent_user_a
        )
        cls.renewal_overdue = Renewal.objects.create(
            tenant=cls.tenant_a,
            policy=cls.policy_cancelled,
            target_date=today - timedelta(days=10),
            status=RenewalStatus.IN_NEGOTIATION,
            owner_user=cls.agent_user_a
        )
        cls.renewal_renewed = Renewal.objects.create(
            tenant=cls.tenant_a,
            policy=cls.policy_renewed,
            target_date=today - timedelta(days=20),
            status=RenewalStatus.RENEWED,
            owner_user=cls.agent_user_a
        )

        # Commissions in Tenant Alpha: 1 RECEIVED ($500.00), 1 PENDING ($300.00)
        cls.comm1 = Commission.objects.create(
            tenant=cls.tenant_a,
            policy=cls.policy_active1,
            producer=cls.producer_a,
            source_amount=Decimal('5000.00'),
            percentage=Decimal('10.00'),
            commission_amount=Decimal('500.00'),
            status=CommissionStatus.RECEIVED
        )
        cls.comm2 = Commission.objects.create(
            tenant=cls.tenant_a,
            policy=cls.policy_active2,
            producer=cls.producer_a,
            source_amount=Decimal('3000.00'),
            percentage=Decimal('10.00'),
            commission_amount=Decimal('300.00'),
            status=CommissionStatus.PENDING
        )

        # Commission Settlement (Repasses) in Tenant Alpha
        cls.settlement_pending = CommissionSettlement.objects.create(
            tenant=cls.tenant_a,
            commission=cls.comm1,
            producer=cls.producer_a,
            basis_amount=Decimal('500.00'),
            percentage=Decimal('30.00'),
            settlement_amount=Decimal('150.00'),
            status=SettlementStatus.PENDING
        )
        cls.settlement_paid = CommissionSettlement.objects.create(
            tenant=cls.tenant_a,
            commission=cls.comm2,
            producer=cls.producer_a,
            basis_amount=Decimal('300.00'),
            percentage=Decimal('33.33'),
            settlement_amount=Decimal('100.00'),
            status=SettlementStatus.PAID
        )

        # CRM Pipeline & Stages in Tenant Alpha
        cls.pipeline_a = Pipeline.objects.create(
            tenant=cls.tenant_a,
            name='Funil Padrão Alpha',
            is_default=True
        )
        cls.stage1 = PipelineStage.objects.create(
            pipeline=cls.pipeline_a,
            name='1. Prospecção',
            order=1,
            color='#4A90E2',
            is_closed=False
        )
        cls.stage2 = PipelineStage.objects.create(
            pipeline=cls.pipeline_a,
            name='2. Proposta Enviada',
            order=2,
            color='#F5A623',
            is_closed=False
        )
        cls.stage3 = PipelineStage.objects.create(
            pipeline=cls.pipeline_a,
            name='3. Fechado / Ganho',
            order=3,
            color='#166534',
            is_closed=True
        )

        # Negotiations in Tenant Alpha
        cls.neg1 = Negotiation.objects.create(
            tenant=cls.tenant_a,
            pipeline=cls.pipeline_a,
            stage=cls.stage1,
            client=cls.client_pf1,
            title='Seguro Auto Civic',
            producer=cls.agent_user_a,
            value_amount=Decimal('2500.00'),
            status=NegotiationStatus.OPEN
        )
        cls.neg2 = Negotiation.objects.create(
            tenant=cls.tenant_a,
            pipeline=cls.pipeline_a,
            stage=cls.stage2,
            client=cls.client_pj1,
            title='Seguro Vida Coletivo Tech',
            producer=cls.agent_user_a,
            value_amount=Decimal('5000.00'),
            status=NegotiationStatus.OPEN
        )
        cls.neg3 = Negotiation.objects.create(
            tenant=cls.tenant_a,
            pipeline=cls.pipeline_a,
            stage=cls.stage3,
            client=cls.client_pj2,
            title='Seguro Frota Alimentos',
            producer=cls.agent_user_a,
            value_amount=Decimal('12000.00'),
            status=NegotiationStatus.WON
        )

    def setUp(self):
        cache.clear()

    def test_client_metrics(self):
        '''
        Verifies client metrics calculation (PRD 35.1):
        total, active, inactive, PF, PJ, new this month.
        '''
        data = DashboardService.get_dashboard_data(self.tenant_a, self.owner_a, force_refresh=True)
        stats = data['client_stats']

        self.assertEqual(stats['total'], 4)
        self.assertEqual(stats['active'], 3)
        self.assertEqual(stats['inactive'], 1)
        self.assertEqual(stats['pf'], 2)
        self.assertEqual(stats['pj'], 2)
        self.assertEqual(stats['new_this_month'], 4)

    def test_proposal_metrics_and_conversion(self):
        '''
        Verifies proposal metrics, new proposals, pipeline sum, and conversion rate.
        '''
        data = DashboardService.get_dashboard_data(self.tenant_a, self.owner_a, force_refresh=True)
        stats = data['proposal_stats']

        self.assertEqual(stats['total'], 3)
        self.assertEqual(stats['converted'], 1)
        # 1 converted / 3 total = 33.3%
        self.assertEqual(stats['conversion_rate'], 33.3)
        self.assertEqual(stats['open_pipeline'], 2)
        # Only quoted and accepted count towards open premium sum ($3500.00)
        self.assertEqual(stats['open_premium_sum'], Decimal('3500.00'))
        self.assertIn(ProposalStatus.DRAFT, stats['status_counts'])
        self.assertIn(ProposalStatus.QUOTED, stats['status_counts'])
        self.assertIn(ProposalStatus.CONVERTED, stats['status_counts'])

    def test_policy_metrics_and_top_breakdowns(self):
        '''
        Verifies active policies, premium, commissions, and top 5 insurers/branches.
        '''
        data = DashboardService.get_dashboard_data(self.tenant_a, self.owner_a, force_refresh=True)
        stats = data['policy_stats']

        self.assertEqual(stats['total'], 4)
        self.assertEqual(stats['active'], 2)
        self.assertEqual(stats['cancelled'], 1)
        # Active premium = 5000 + 3000 = 8000
        self.assertEqual(stats['total_premium'], Decimal('8000.00'))
        # Active commission = 500 + 300 = 800
        self.assertEqual(stats['total_commission'], Decimal('800.00'))

        # Top Insurers
        top_insurers = stats['top_insurers']
        self.assertEqual(len(top_insurers), 2)
        insurer_names = [ins['insurer__name'] for ins in top_insurers]
        self.assertIn('Porto Seguro', insurer_names)
        self.assertIn('Bradesco Seguros', insurer_names)
        self.assertEqual(top_insurers[0]['insurer__name'], 'Porto Seguro')
        self.assertEqual(top_insurers[0]['total_premium'], Decimal('5000.00'))

        # Top Branches
        top_branches = stats['top_branches']
        self.assertEqual(len(top_branches), 2)
        branch_names = [br['branch__name'] for br in top_branches]
        self.assertIn('Automóvel', branch_names)
        self.assertIn('Vida Individual', branch_names)

    def test_claim_metrics_and_sinistrality(self):
        '''
        Verifies claim statistics and calculation of sinistrality rate.
        Total active premium = $8,000.00; Total claims = $4,000.00 => Sinistrality = 50.0%
        '''
        data = DashboardService.get_dashboard_data(self.tenant_a, self.owner_a, force_refresh=True)
        stats = data['claim_stats']

        self.assertEqual(stats['total'], 2)
        self.assertEqual(stats['open_count'], 1)
        self.assertEqual(stats['paid_count'], 1)
        self.assertEqual(stats['total_amount'], Decimal('4000.00'))
        self.assertEqual(stats['open_amount'], Decimal('1500.00'))
        self.assertEqual(stats['sinistrality_rate'], 50.0)

    def test_renewal_metrics_and_retention(self):
        '''
        Verifies pending renewals (30d, 60d), overdue items, and retention rate.
        '''
        data = DashboardService.get_dashboard_data(self.tenant_a, self.owner_a, force_refresh=True)
        stats = data['renewal_stats']

        self.assertEqual(stats['total'], 4)
        self.assertEqual(stats['pending_30'], 1)  # within 15 days
        self.assertEqual(stats['pending_60'], 2)  # within 15 and 45 days
        self.assertEqual(stats['overdue'], 1)     # 10 days ago
        self.assertEqual(stats['renewed'], 1)
        # 1 renewed / 4 total = 25.0%
        self.assertEqual(stats['retention_rate'], 25.0)

    def test_commission_and_settlement_metrics(self):
        '''
        Verifies commission totals, settlements (repasses), and top producers.
        '''
        data = DashboardService.get_dashboard_data(self.tenant_a, self.owner_a, force_refresh=True)
        stats = data['commission_stats']

        self.assertEqual(stats['total_amount'], Decimal('800.00'))
        self.assertEqual(stats['received_amount'], Decimal('500.00'))
        self.assertEqual(stats['pending_amount'], Decimal('300.00'))
        self.assertEqual(stats['settlement_pending_count'], 1)
        self.assertEqual(stats['settlement_pending_amount'], Decimal('150.00'))
        self.assertEqual(stats['settlement_paid_count'], 1)
        self.assertEqual(stats['settlement_paid_amount'], Decimal('100.00'))

        # Top Producers (visible to OWNER)
        top_producers = stats['top_producers']
        self.assertEqual(len(top_producers), 1)
        self.assertEqual(top_producers[0]['producer__name'], 'Marcos Corretor Autônomo')
        self.assertEqual(top_producers[0]['total_commission'], Decimal('800.00'))

    def test_crm_funnel_integration(self):
        '''
        Verifies CRM funnel metrics integration preserving stage order (PRD 35.2).
        '''
        data = DashboardService.get_dashboard_data(self.tenant_a, self.owner_a, force_refresh=True)
        funnel = data['funnel_metrics']

        self.assertIsNotNone(funnel)
        self.assertEqual(funnel['total_count'], 3)
        self.assertEqual(funnel['won_count'], 1)
        self.assertEqual(funnel['total_value'], Decimal('19500.00'))  # 2500 + 5000 + 12000
        # 1 won out of 1 closed = 100.0%
        self.assertEqual(funnel['win_rate'], 100.0)

        stages = funnel['stages']
        self.assertEqual(len(stages), 3)
        self.assertEqual(stages[0]['name'], '1. Prospecção')
        self.assertEqual(stages[0]['count'], 1)
        self.assertEqual(stages[1]['name'], '2. Proposta Enviada')
        self.assertEqual(stages[1]['count'], 1)
        self.assertEqual(stages[2]['name'], '3. Fechado / Ganho')
        self.assertEqual(stages[2]['count'], 1)

    def test_multi_tenant_isolation_ac12(self):
        '''
        Verifies that Tenant Alpha metrics never leak Tenant Beta records and vice-versa (AC-12).
        '''
        alpha_data = DashboardService.get_dashboard_data(self.tenant_a, self.owner_a, force_refresh=True)
        beta_data = DashboardService.get_dashboard_data(self.tenant_b, self.owner_b, force_refresh=True)

        # Alpha should have 4 clients, Beta has 1
        self.assertEqual(alpha_data['client_stats']['total'], 4)
        self.assertEqual(beta_data['client_stats']['total'], 1)

        # Alpha premium is 8,000.00, Beta is 25,000.00
        self.assertEqual(alpha_data['policy_stats']['total_premium'], Decimal('8000.00'))
        self.assertEqual(beta_data['policy_stats']['total_premium'], Decimal('25000.00'))

        # Alpha claims is 4,000.00, Beta claims is 50,000.00
        self.assertEqual(alpha_data['claim_stats']['total_amount'], Decimal('4000.00'))
        self.assertEqual(beta_data['claim_stats']['total_amount'], Decimal('50000.00'))

    def test_rbac_scoping_owner_vs_agent_vs_operational(self):
        '''
        Verifies permission matrix scoping:
        - OWNER sees total brokerage metrics and top producers.
        - AGENT sees personal production only; top producers ranking is omitted.
        - OPERATIONAL sees operational metrics without confidential commercial rankings.
        '''
        # Owner
        owner_data = DashboardService.get_dashboard_data(self.tenant_a, self.owner_a, force_refresh=True)
        self.assertFalse(owner_data['is_restricted'])
        self.assertFalse(owner_data['is_operational'])
        self.assertTrue(len(owner_data['commission_stats']['top_producers']) > 0)

        # Agent
        agent_data = DashboardService.get_dashboard_data(self.tenant_a, self.agent_user_a, force_refresh=True)
        self.assertTrue(agent_data['is_restricted'])
        self.assertFalse(agent_data['is_operational'])
        self.assertEqual(agent_data['commission_stats']['top_producers'], [])

        # Operational
        op_data = DashboardService.get_dashboard_data(self.tenant_a, self.operational_user_a, force_refresh=True)
        self.assertFalse(op_data['is_restricted'])
        self.assertTrue(op_data['is_operational'])
        self.assertEqual(op_data['commission_stats']['top_producers'], [])

    def test_dashboard_caching_and_force_refresh(self):
        '''
        Verifies that dashboard data is cached and can be refreshed on demand (force_refresh=True).
        '''
        # First call caches data
        data1 = DashboardService.get_dashboard_data(self.tenant_a, self.owner_a, force_refresh=True)
        self.assertEqual(data1['client_stats']['total'], 4)

        # Create a new client directly in the database
        Client.objects.create(
            tenant=self.tenant_a,
            person_type=PersonType.INDIVIDUAL,
            name='Novo Cliente Criado no DB',
            tax_id='55555555555',
            email='novo@db.com',
            is_active=True
        )

        # Second call (without force_refresh) MUST hit the cache and still return 4
        data2 = DashboardService.get_dashboard_data(self.tenant_a, self.owner_a, force_refresh=False)
        self.assertEqual(data2['client_stats']['total'], 4)

        # Third call with force_refresh=True MUST invalidate cache and return 5
        data3 = DashboardService.get_dashboard_data(self.tenant_a, self.owner_a, force_refresh=True)
        self.assertEqual(data3['client_stats']['total'], 5)

    def test_query_efficiency_assert_no_n_plus_one(self):
        '''
        Sprint 10 requirement: Revisar N+1.
        Verifies that DashboardService executes aggregate queries in a small, bounded number of SQL statements.
        '''
        # Warm-up / force cache bypass to test cold query count
        cache.clear()

        # Measure query count
        with self.assertNumQueries(16):
            # Strictly bounded queries for all KPI domain areas:
            # 1. user membership
            # 2. client aggregate
            # 3. proposal aggregate
            # 4. proposal status group-by
            # 5. policy aggregate
            # 6. top insurers group-by
            # 7. top branches group-by
            # 8. claim aggregate
            # 9. renewal aggregate
            # 10. commission aggregate
            # 11. settlement aggregate
            # 12. top producers group-by
            # 13. pipeline lookup
            # 14. pipeline stages
            # 15. funnel overall aggregate
            # 16. funnel stages group-by
            data = DashboardService.get_dashboard_data(self.tenant_a, self.owner_a, force_refresh=True)
            self.assertIsNotNone(data)

        # When cached, it should execute 0 database queries!
        with self.assertNumQueries(0):
            cached_data = DashboardService.get_dashboard_data(self.tenant_a, self.owner_a, force_refresh=False)
            self.assertIsNotNone(cached_data)

    def test_tenant_dashboard_view_http_rendering(self):
        '''
        Verifies that TenantDashboardView responds with 200 OK, renders template,
        and injects all KPI indicators into the context.
        '''
        self.client.force_login(self.owner_a)
        session = self.client.session
        session['active_tenant_id'] = str(self.tenant_a.id)
        session.save()

        url = reverse('tenants:dashboard')
        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'tenants/dashboard.html')
        self.assertContains(response, 'Alpha Seguros')
        self.assertContains(response, 'Visão Consolidada da Corretora')
        self.assertContains(response, 'Funil Comercial')
        self.assertContains(response, 'Radar de Renovações')
        self.assertContains(response, 'Comissões & Repasses')

        # Test refresh parameter ?refresh=1
        refresh_response = self.client.get(f'{url}?refresh=1')
        self.assertEqual(refresh_response.status_code, 200)


class TenantOnboardingTestCase(TestCase):
    '''
    Tests for Tenant Onboarding, CNPJ and Razão Social validation,
    and automatic Free plan assignment (RF-02, RF-27, Sprint 16).
    '''

    def test_cnpj_validator_functions(self):
        # Valid CNPJs
        self.assertTrue(is_valid_cnpj('61.198.164/0001-60'))  # Porto Seguro
        self.assertTrue(is_valid_cnpj('00.000.000/0001-91'))  # Banco do Brasil
        self.assertTrue(is_valid_cnpj('33.000.167/0001-01'))  # Petrobras
        self.assertTrue(is_valid_cnpj('61198164000160'))      # Raw digits

        # Invalid CNPJs
        self.assertFalse(is_valid_cnpj(''))
        self.assertFalse(is_valid_cnpj('1234567890'))         # Too short
        self.assertFalse(is_valid_cnpj('123456789012345'))    # Too long
        self.assertFalse(is_valid_cnpj('00000000000000'))     # Repeating digits
        self.assertFalse(is_valid_cnpj('11111111111111'))     # Repeating digits
        self.assertFalse(is_valid_cnpj('61.198.164/0001-99')) # Bad check digits

        # Format helper
        self.assertEqual(format_cnpj('61198164000160'), '61.198.164/0001-60')

    def test_legal_name_validator_functions(self):
        # Valid corporate names
        self.assertIsNone(validate_legal_name('Seguro Fácil Corretagem Ltda'))
        self.assertIsNone(validate_legal_name('Alpha Seguros S.A.'))

        # Invalid corporate names
        from django.core.exceptions import ValidationError
        with self.assertRaises(ValidationError):
            validate_legal_name('ABC')  # Too short (< 5 chars)
        with self.assertRaises(ValidationError):
            validate_legal_name('1234567')  # No alphabetic characters

    def test_onboarding_form_valid_data(self):
        form_data = {
            'user_email': 'novo.titular@corretorapro.com.br',
            'user_password': 'SuperPassword123!',
            'user_first_name': 'Rodrigo',
            'user_last_name': 'Mendes',
            'tenant_name': 'Pro Seguros',
            'tenant_legal_name': 'Pro Corretora de Seguros Ltda',
            'tenant_tax_id': '61.198.164/0001-60',
            'tenant_phone': '(11) 9999-8888',
        }
        form = TenantOnboardingForm(data=form_data)
        self.assertTrue(form.is_valid(), form.errors)

        tenant, user, membership = form.save()
        self.assertEqual(tenant.name, 'Pro Seguros')
        self.assertEqual(tenant.legal_name, 'Pro Corretora de Seguros Ltda')
        self.assertEqual(tenant.tax_id, '61.198.164/0001-60')
        self.assertEqual(tenant.plan, TenantPlan.FREE)  # Mandatory Free plan
        self.assertTrue(tenant.is_active)

        self.assertEqual(user.email, 'novo.titular@corretorapro.com.br')
        self.assertEqual(membership.tenant, tenant)
        self.assertEqual(membership.user, user)
        self.assertEqual(membership.role, TenantMembershipRole.OWNER)

    def test_onboarding_form_invalid_cnpj(self):
        form_data = {
            'user_email': 'erro.cnpj@corretora.com.br',
            'user_password': 'SuperPassword123!',
            'user_first_name': 'Ana',
            'user_last_name': 'Costa',
            'tenant_name': 'Corretora Inválida',
            'tenant_legal_name': 'Corretora Inválida Ltda',
            'tenant_tax_id': '61.198.164/0001-99',  # Invalid check digit
        }
        form = TenantOnboardingForm(data=form_data)
        self.assertFalse(form.is_valid())
        self.assertIn('tenant_tax_id', form.errors)
        self.assertIn('dígitos verificadores', form.errors['tenant_tax_id'][0])

    def test_onboarding_form_invalid_legal_name(self):
        form_data = {
            'user_email': 'erro.razao@corretora.com.br',
            'user_password': 'SuperPassword123!',
            'user_first_name': 'Ana',
            'user_last_name': 'Costa',
            'tenant_name': 'Corretora Inválida',
            'tenant_legal_name': '123',  # Too short and no letters
            'tenant_tax_id': '61.198.164/0001-60',
        }
        form = TenantOnboardingForm(data=form_data)
        self.assertFalse(form.is_valid())
        self.assertIn('tenant_legal_name', form.errors)

    def test_onboarding_form_duplicate_cnpj(self):
        Tenant.objects.create(
            name='Corretora Existente',
            legal_name='Corretora Existente Ltda',
            tax_id='61.198.164/0001-60',
            plan=TenantPlan.FREE,
        )
        form_data = {
            'user_email': 'dup@corretora.com.br',
            'user_password': 'SuperPassword123!',
            'user_first_name': 'Ana',
            'user_last_name': 'Costa',
            'tenant_name': 'Nova Corretora',
            'tenant_legal_name': 'Nova Corretora Ltda',
            'tenant_tax_id': '61198164000160',  # Same CNPJ unformatted
        }
        form = TenantOnboardingForm(data=form_data)
        self.assertFalse(form.is_valid())
        self.assertIn('tenant_tax_id', form.errors)
        self.assertIn('Já existe uma corretora cadastrada', form.errors['tenant_tax_id'][0])

    def test_onboarding_view_get(self):
        resp = self.client.get(reverse('tenants:onboarding'))
        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, 'tenants/onboarding.html')
        self.assertContains(resp, 'Cadastre sua Corretora')
        self.assertContains(resp, 'Plano Gratuito Habilitado')

    def test_onboarding_view_post_success(self):
        post_data = {
            'user_email': 'titular.onboarding@test.com.br',
            'user_password': 'SecurePassword456!',
            'user_first_name': 'Lucas',
            'user_last_name': 'Ferreira',
            'tenant_name': 'Titan Seguros',
            'tenant_legal_name': 'Titan Corretora de Seguros Ltda',
            'tenant_tax_id': '33.000.167/0001-01',
            'tenant_phone': '(21) 2222-3333',
        }
        resp = self.client.post(reverse('tenants:onboarding'), data=post_data)
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.url, reverse('tenants:dashboard'))

        # Check tenant created
        tenant = Tenant.objects.filter(tax_id='33.000.167/0001-01').first()
        self.assertIsNotNone(tenant)
        self.assertEqual(tenant.plan, TenantPlan.FREE)

        # Check user logged in and active tenant in session
        self.assertIn('_auth_user_id', self.client.session)
        self.assertEqual(self.client.session['active_tenant_id'], str(tenant.id))

    def test_onboarding_view_post_validation_error(self):
        post_data = {
            'user_email': 'invalido@test.com.br',
            'user_password': '123',
            'tenant_name': '',  # empty
            'tenant_legal_name': '123',  # invalid
            'tenant_tax_id': '00000000000000',  # invalid repeating CNPJ
        }
        resp = self.client.post(reverse('tenants:onboarding'), data=post_data)
        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, 'tenants/onboarding.html')
        self.assertFormError(resp.context['form'], 'tenant_name', 'Este campo é obrigatório.')
        self.assertFormError(resp.context['form'], 'tenant_tax_id', 'CNPJ inválido. Os dígitos verificadores informados são inconsistentes.')

    def test_accounts_register_redirects_to_onboarding(self):
        resp = self.client.get(reverse('accounts:register'))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.url, reverse('tenants:onboarding'))

