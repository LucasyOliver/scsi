'''
Unit and integration tests for Commissions domain (Sprint 7).
Covers Models, CommissionService, Calculations, Settlements, Approvals, Hierarchy, Reports, and Multi-tenant Isolation.
'''

import csv
import io
from decimal import Decimal
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase, Client as HttpClient
from django.urls import reverse
from django.utils import timezone

from accounts.models import CustomUser
from clients.models import Client, PersonType as ClientPersonType
from commissions.models import (
    Agent,
    Commission,
    CommissionBaseType,
    CommissionRule,
    CommissionSettlement,
    CommissionStatus,
    PersonType,
    Producer,
    SettlementStatus,
)
from commissions.services import CommissionService
from insurance.models import InsuranceBranch, Policy, PolicyStatus
from insurers.models import Insurer
from tenants.models import Tenant, TenantMembership, TenantMembershipRole, TenantPlan


class CommissionsBaseTestCase(TestCase):
    '''
    Base test fixture for Commissions domain.
    Sets up tenants, users with distinct RBAC roles, insurer, branch, and policy.
    '''

    def setUp(self):
        # 1. Tenants
        self.tenant1 = Tenant.objects.create(
            name='Alpha Corretora de Seguros',
            legal_name='Alpha Seguros Ltda',
            tax_id='11111111000101',
            slug='alpha-seguros',
            plan=TenantPlan.FREE,
        )
        self.tenant2 = Tenant.objects.create(
            name='Beta Corretora',
            legal_name='Beta Seguros Ltda',
            tax_id='22222222000102',
            slug='beta-seguros',
            plan=TenantPlan.FREE,
        )

        # 2. Users for Tenant 1
        self.owner1 = CustomUser.objects.create_user(
            email='owner1@alpha.com.br',
            password='Password123!',
            first_name='Carlos',
            last_name='Diretor'
        )
        TenantMembership.objects.create(
            tenant=self.tenant1,
            user=self.owner1,
            role=TenantMembershipRole.OWNER,
            is_active=True
        )

        self.manager1 = CustomUser.objects.create_user(
            email='manager1@alpha.com.br',
            password='Password123!',
            first_name='Marcos',
            last_name='Gerente'
        )
        TenantMembership.objects.create(
            tenant=self.tenant1,
            user=self.manager1,
            role=TenantMembershipRole.MANAGER,
            is_active=True
        )

        self.producer_user1 = CustomUser.objects.create_user(
            email='producer1@alpha.com.br',
            password='Password123!',
            first_name='Pedro',
            last_name='Produtor'
        )
        TenantMembership.objects.create(
            tenant=self.tenant1,
            user=self.producer_user1,
            role=TenantMembershipRole.PRODUCER,
            is_active=True
        )

        # User for Tenant 2
        self.owner2 = CustomUser.objects.create_user(
            email='owner2@beta.com.br',
            password='Password123!',
            first_name='Roberto',
            last_name='Beta'
        )
        TenantMembership.objects.create(
            tenant=self.tenant2,
            user=self.owner2,
            role=TenantMembershipRole.OWNER,
            is_active=True
        )

        # 3. Domain Entities for Tenant 1
        self.insurer1 = Insurer.objects.create(
            tenant=self.tenant1,
            name='Porto Seguro Cia',
            code='PORTO'
        )
        self.branch1 = InsuranceBranch.objects.create(
            tenant=self.tenant1,
            name='Automóvel Individual',
            code='AUTO'
        )
        self.client1 = Client.objects.create(
            tenant=self.tenant1,
            name='Transportadora Santos Ltda',
            person_type=ClientPersonType.COMPANY,
            tax_id='33333333000103'
        )
        self.policy1 = Policy.objects.create(
            tenant=self.tenant1,
            client=self.client1,
            insurer=self.insurer1,
            branch=self.branch1,
            policy_number='APO-ALPHA-001',
            status=PolicyStatus.ACTIVE,
            start_date=timezone.now().date(),
            end_date=timezone.now().date() + timezone.timedelta(days=365),
            premium_amount=Decimal('10000.00'),
            commission_amount=Decimal('0.00'),
        )

        # Commercial Network
        self.agent1 = Agent.objects.create(
            tenant=self.tenant1,
            name='Santos Consultoria & Seguros',
            person_type=PersonType.COMPANY,
            tax_id='55555555000155',
            email='agente@santos.com.br',
            is_active=True
        )
        self.producer1 = Producer.objects.create(
            tenant=self.tenant1,
            agent=self.agent1,
            name='Pedro Henrique Alves',
            tax_id='66666666677',
            email='producer1@alpha.com.br',
            user=self.producer_user1,
            is_active=True
        )

    def _login_with_tenant(self, client, user, tenant):
        client.login(email=user.email, password='Password123!')
        session = client.session
        session['active_tenant_id'] = str(tenant.id)
        session.save()


class CommissionModelTests(CommissionsBaseTestCase):
    '''
    Unit tests for Agent, Producer, CommissionRule, Commission, and CommissionSettlement models.
    '''

    def test_agent_unique_tax_id_per_tenant(self):
        '''Duplicate tax_id within the same tenant raises IntegrityError.'''
        from django.db import IntegrityError
        with self.assertRaises(IntegrityError):
            Agent.objects.create(
                tenant=self.tenant1,
                name='Outro Agente com mesmo CNPJ',
                tax_id='55555555000155'
            )

    def test_producer_different_tenant_allowed_same_tax_id(self):
        '''Different tenants can have producers with the same tax_id.'''
        p2 = Producer.objects.create(
            tenant=self.tenant2,
            name='Produtor Beta',
            tax_id='66666666677'
        )
        self.assertEqual(p2.tax_id, self.producer1.tax_id)
        self.assertNotEqual(p2.tenant, self.producer1.tenant)

    def test_producer_cross_tenant_agent_rejection(self):
        '''Producer cannot reference an Agent from another tenant.'''
        agent_tenant2 = Agent.objects.create(
            tenant=self.tenant2,
            name='Agente Beta',
            tax_id='99999999000199'
        )
        prod_invalid = Producer(
            tenant=self.tenant1,
            agent=agent_tenant2,
            name='Produtor Inválido',
            tax_id='11122233344'
        )
        with self.assertRaises(ValidationError):
            prod_invalid.clean()

    def test_rule_percentage_boundary_validation(self):
        '''Commission rule percentage must be between 0 and 100%.'''
        rule_invalid = CommissionRule(
            tenant=self.tenant1,
            name='Regra Inválida',
            percentage=Decimal('150.00'),
            base_type=CommissionBaseType.PREMIUM
        )
        with self.assertRaises(ValidationError):
            rule_invalid.clean()


class CommissionServiceCalculationTests(CommissionsBaseTestCase):
    '''
    Tests for CommissionService calculation engine, rule matching, and settlements generation.
    '''

    def test_calculate_policy_commission_default_rate(self):
        '''When no specific rule exists, applies default standard rate (15% brokerage, 50% repasse).'''
        commission, settlements = CommissionService.calculate_policy_commission(
            policy=self.policy1,
            producer=self.producer1,
            overwrite=True
        )
        # Policy premium = R$ 10.000,00 -> Brokerage 15% = R$ 1.500,00
        self.assertEqual(commission.source_amount, Decimal('10000.00'))
        self.assertEqual(commission.percentage, Decimal('15.00'))
        self.assertEqual(commission.commission_amount, Decimal('1500.00'))
        self.assertEqual(commission.status, CommissionStatus.PENDING)

        # Producer repasse (50% over brokerage commission R$ 1.500,00 = R$ 750,00)
        # Supervising Agent repasse (10% over brokerage commission R$ 1.500,00 = R$ 150,00)
        self.assertEqual(len(settlements), 2)
        prod_settle = next(s for s in settlements if s.producer == self.producer1)
        agent_settle = next(s for s in settlements if s.agent == self.agent1)

        self.assertEqual(prod_settle.basis_amount, Decimal('1500.00'))
        self.assertEqual(prod_settle.percentage, Decimal('50.00'))
        self.assertEqual(prod_settle.settlement_amount, Decimal('750.00'))
        self.assertEqual(prod_settle.status, SettlementStatus.PENDING)

        self.assertEqual(agent_settle.basis_amount, Decimal('1500.00'))
        self.assertEqual(agent_settle.percentage, Decimal('10.00'))
        self.assertEqual(agent_settle.settlement_amount, Decimal('150.00'))

    def test_calculate_policy_commission_with_matching_rules(self):
        '''Specific rules for insurer and producer take precedence over defaults.'''
        # Brokerage rule: 20% for Porto Seguro
        CommissionRule.objects.create(
            tenant=self.tenant1,
            name='Regra Especial Porto Seguro',
            insurer=self.insurer1,
            base_type=CommissionBaseType.PREMIUM,
            percentage=Decimal('20.00'),
            priority=50,
            is_active=True
        )
        # Producer rule: 60% of brokerage commission
        CommissionRule.objects.create(
            tenant=self.tenant1,
            name='Regra Especial Pedro Alves',
            producer=self.producer1,
            base_type=CommissionBaseType.COMMISSION,
            percentage=Decimal('60.00'),
            priority=50,
            is_active=True
        )

        commission, settlements = CommissionService.calculate_policy_commission(
            policy=self.policy1,
            producer=self.producer1,
            overwrite=True
        )
        # 20% of 10.000 = R$ 2.000,00
        self.assertEqual(commission.percentage, Decimal('20.00'))
        self.assertEqual(commission.commission_amount, Decimal('2000.00'))
        self.assertIn('Regra Especial Porto Seguro', commission.rule_reference)

        # Producer: 60% of 2.000 = R$ 1.200,00
        prod_settle = next(s for s in settlements if s.producer == self.producer1)
        self.assertEqual(prod_settle.percentage, Decimal('60.00'))
        self.assertEqual(prod_settle.settlement_amount, Decimal('1200.00'))


class CommissionServiceApprovalTests(CommissionsBaseTestCase):
    '''
    Tests for settlement approval and payout workflows.
    '''

    def setUp(self):
        super().setUp()
        self.commission, self.settlements = CommissionService.calculate_policy_commission(
            policy=self.policy1,
            producer=self.producer1,
            overwrite=True
        )
        self.settlement = self.settlements[0]

    def test_manager_can_approve_settlement(self):
        '''Manager can approve a pending settlement.'''
        approved = CommissionService.approve_settlement(self.settlement, self.manager1)
        self.assertEqual(approved.status, SettlementStatus.APPROVED)
        self.assertEqual(approved.approved_by, self.manager1)
        self.assertIsNotNone(approved.approved_at)

    def test_producer_blocked_from_approving_own_settlement(self):
        '''Producer cannot approve their own settlement (PermissionDenied).'''
        with self.assertRaises(PermissionDenied):
            CommissionService.approve_settlement(self.settlement, self.producer_user1)

    def test_owner_can_mark_approved_settlement_as_paid(self):
        '''Owner can mark an approved settlement as paid.'''
        CommissionService.approve_settlement(self.settlement, self.manager1)
        paid = CommissionService.mark_settlement_paid(self.settlement, self.owner1)
        self.assertEqual(paid.status, SettlementStatus.PAID)
        self.assertIsNotNone(paid.paid_at)

    def test_cannot_pay_unapproved_settlement(self):
        '''Attempting to pay a pending settlement raises ValidationError.'''
        with self.assertRaises(ValidationError):
            CommissionService.mark_settlement_paid(self.settlement, self.owner1)


class CommercialReportTests(CommissionsBaseTestCase):
    '''
    Tests for Commercial Intelligence and Commission Report aggregation.
    '''

    def test_commercial_report_data_aggregation(self):
        '''Report accurately aggregates premium, commissions, repasses and net revenue.'''
        comm, settlements = CommissionService.calculate_policy_commission(
            policy=self.policy1,
            producer=self.producer1,
            overwrite=True
        )
        CommissionService.approve_settlement(settlements[0], self.owner1)
        CommissionService.mark_settlement_paid(settlements[0], self.owner1)

        report = CommissionService.get_commercial_report_data(tenant=self.tenant1)
        self.assertEqual(report['total_policies'], 1)
        self.assertEqual(report['total_premium'], Decimal('10000.00'))
        self.assertEqual(report['total_commission'], Decimal('1500.00'))
        self.assertEqual(report['total_settlements'], Decimal('900.00'))  # 750 (producer) + 150 (agent)
        self.assertEqual(report['paid_settlements'], Decimal('750.00'))
        self.assertEqual(report['net_brokerage_revenue'], Decimal('600.00'))  # 1500 - 900


class CommissionViewsIntegrationTests(CommissionsBaseTestCase):
    '''
    Integration tests for HTTP views (Listings, Approvals, Batch, Reports, and CSV Export).
    '''

    def setUp(self):
        super().setUp()
        self.commission, self.settlements = CommissionService.calculate_policy_commission(
            policy=self.policy1,
            producer=self.producer1,
            overwrite=True
        )
        self.settlement = self.settlements[0]

    def test_commission_list_view_renders(self):
        '''Commission list renders successfully with KPI cards.'''
        client = HttpClient()
        self._login_with_tenant(client, self.owner1, self.tenant1)

        response = client.get(reverse('commissions:commission_list'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'APO-ALPHA-001')
        self.assertContains(response, '1500')

    def test_settlement_approve_view_post(self):
        '''POST to settlement_approve changes status to APPROVED.'''
        client = HttpClient()
        self._login_with_tenant(client, self.manager1, self.tenant1)

        url = reverse('commissions:settlement_approve', kwargs={'pk': self.settlement.pk})
        response = client.post(url)
        self.assertEqual(response.status_code, 302)

        self.settlement.refresh_from_db()
        self.assertEqual(self.settlement.status, SettlementStatus.APPROVED)

    def test_settlement_batch_approve_view_post(self):
        '''Batch approval approves multiple selected pending settlements.'''
        client = HttpClient()
        self._login_with_tenant(client, self.owner1, self.tenant1)

        url = reverse('commissions:settlement_batch_approve')
        ids = [str(s.pk) for s in self.settlements]
        response = client.post(url, data={'selected_ids': ids})
        self.assertEqual(response.status_code, 302)

        for s in self.settlements:
            s.refresh_from_db()
            self.assertEqual(s.status, SettlementStatus.APPROVED)

    def test_commercial_report_view_renders(self):
        '''Commercial report view renders with KPIs and producer rankings.'''
        client = HttpClient()
        self._login_with_tenant(client, self.owner1, self.tenant1)

        response = client.get(reverse('commissions:report'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Pedro Henrique Alves')
        self.assertContains(response, '10000')

    def test_export_csv_view(self):
        '''Export CSV returns valid CSV file with correct headers and data.'''
        client = HttpClient()
        self._login_with_tenant(client, self.owner1, self.tenant1)

        url = reverse('commissions:report_export_csv')
        response = client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'text/csv; charset=utf-8')
        content = response.content.decode('utf-8')
        self.assertIn('APO-ALPHA-001', content)
        self.assertIn('Pedro Henrique Alves', content)

    def test_multi_tenant_isolation_prevents_cross_tenant_access(self):
        '''User from Tenant 2 cannot access Tenant 1 commission detail (HTTP 404).'''
        client = HttpClient()
        self._login_with_tenant(client, self.owner2, self.tenant2)

        url = reverse('commissions:commission_detail', kwargs={'pk': self.commission.pk})
        response = client.get(url)
        self.assertEqual(response.status_code, 404)
