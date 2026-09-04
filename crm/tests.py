'''
Unit and integration tests for CRM domain (Sprint 6).
Covers Models, Services, Authorization, Drag & Drop, Reordering, and Funnel Metrics.
'''

import json
from decimal import Decimal
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase, Client as HttpClient
from django.urls import reverse
from django.utils import timezone

from accounts.models import CustomUser
from clients.models import Client, PersonType
from crm.models import Negotiation, NegotiationMovement, NegotiationStatus, Pipeline, PipelineStage
from crm.services import CRMService
from tenants.models import Tenant, TenantMembership, TenantMembershipRole, TenantPlan


class CRMBaseTestCase(TestCase):
    '''
    Base setup for CRM test cases with multi-tenant users and basic structures.
    '''

    def setUp(self):
        # Tenant 1
        self.tenant1 = Tenant.objects.create(
            name='Alpha Corretora de Seguros',
            legal_name='Alpha Seguros Ltda',
            tax_id='11111111000101',
            slug='alpha-seguros',
            plan=TenantPlan.FREE,
        )

        # Tenant 2
        self.tenant2 = Tenant.objects.create(
            name='Beta Seguros',
            legal_name='Beta Corretora Ltda',
            tax_id='22222222000102',
            slug='beta-seguros',
            plan=TenantPlan.FREE,
        )

        # Users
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

        self.producer1 = CustomUser.objects.create_user(
            email='producer1@alpha.com.br',
            password='Password123!',
            first_name='Pedro',
            last_name='Produtor'
        )
        TenantMembership.objects.create(
            tenant=self.tenant1,
            user=self.producer1,
            role=TenantMembershipRole.PRODUCER,
            is_active=True
        )

        self.producer2 = CustomUser.objects.create_user(
            email='producer2@alpha.com.br',
            password='Password123!',
            first_name='Mariana',
            last_name='Produtora'
        )
        TenantMembership.objects.create(
            tenant=self.tenant1,
            user=self.producer2,
            role=TenantMembershipRole.PRODUCER,
            is_active=True
        )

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

        # Clients
        self.client1 = Client.objects.create(
            tenant=self.tenant1,
            name='Empresa Alfa Cliente',
            person_type=PersonType.COMPANY,
            tax_id='33333333000103'
        )
        self.client2 = Client.objects.create(
            tenant=self.tenant2,
            name='Empresa Beta Cliente',
            person_type=PersonType.COMPANY,
            tax_id='44444444000104'
        )

        # Pipeline & Stages for Tenant 1
        self.pipeline1 = Pipeline.objects.create(
            tenant=self.tenant1,
            name='Funil Comercial Principal',
            is_default=True,
            is_active=True
        )
        self.stage1 = PipelineStage.objects.create(
            pipeline=self.pipeline1,
            name='1. Lead',
            order=1,
            color='#2563EB',
            is_closed=False
        )
        self.stage2 = PipelineStage.objects.create(
            pipeline=self.pipeline1,
            name='2. Proposta',
            order=2,
            color='#D97706',
            is_closed=False
        )
        self.stage_won = PipelineStage.objects.create(
            pipeline=self.pipeline1,
            name='3. Fechada / Ganha',
            order=3,
            color='#166534',
            is_closed=True
        )
        self.stage_lost = PipelineStage.objects.create(
            pipeline=self.pipeline1,
            name='4. Perdida',
            order=4,
            color='#D64545',
            is_closed=True
        )

        # Pipeline for Tenant 2
        self.pipeline2 = Pipeline.objects.create(
            tenant=self.tenant2,
            name='Funil Beta',
            is_default=True,
            is_active=True
        )
        self.stage_beta = PipelineStage.objects.create(
            pipeline=self.pipeline2,
            name='1. Contato',
            order=1,
            color='#2563EB',
            is_closed=False
        )


class CRMModelTests(CRMBaseTestCase):
    '''
    Unit tests for Pipeline, PipelineStage, Negotiation, and NegotiationMovement models.
    '''

    def test_pipeline_default_toggle(self):
        '''Setting a new pipeline as default unsets the previous default pipeline.'''
        pipe2 = Pipeline.objects.create(
            tenant=self.tenant1,
            name='Segundo Funil de Vendas',
            is_default=True,
            is_active=True
        )
        self.pipeline1.refresh_from_db()
        self.assertTrue(pipe2.is_default)
        self.assertFalse(self.pipeline1.is_default)

    def test_pipeline_unique_name_per_tenant(self):
        '''Pipelines within the same tenant must have unique names.'''
        from django.db import IntegrityError
        with self.assertRaises(IntegrityError):
            Pipeline.objects.create(
                tenant=self.tenant1,
                name='Funil Comercial Principal'
            )

    def test_negotiation_stage_pipeline_mismatch(self):
        '''Negotiation cannot have a stage that belongs to a different pipeline.'''
        neg = Negotiation(
            tenant=self.tenant1,
            client=self.client1,
            pipeline=self.pipeline1,
            stage=self.stage_beta,  # from pipeline2!
            producer=self.producer1,
            title='Oportunidade Inválida',
            value_amount=Decimal('5000.00'),
        )
        with self.assertRaises(ValidationError):
            neg.clean()

    def test_negotiation_cross_tenant_client_rejection(self):
        '''Negotiation client must belong to the same tenant.'''
        neg = Negotiation(
            tenant=self.tenant1,
            client=self.client2,  # belongs to tenant2!
            pipeline=self.pipeline1,
            stage=self.stage1,
            producer=self.producer1,
            title='Cliente Cross-Tenant',
            value_amount=Decimal('2000.00'),
        )
        with self.assertRaises(ValidationError):
            neg.clean()


class CRMServiceTests(CRMBaseTestCase):
    '''
    Unit tests for CRMService business logic and authorization.
    '''

    def setUp(self):
        super().setUp()
        self.neg_pedro = Negotiation.objects.create(
            tenant=self.tenant1,
            client=self.client1,
            pipeline=self.pipeline1,
            stage=self.stage1,
            producer=self.producer1,
            title='Seguro Frota Alpha Pedro',
            value_amount=Decimal('10000.00'),
            status=NegotiationStatus.OPEN
        )
        self.neg_mariana = Negotiation.objects.create(
            tenant=self.tenant1,
            client=self.client1,
            pipeline=self.pipeline1,
            stage=self.stage1,
            producer=self.producer2,
            title='Seguro Vida Mariana',
            value_amount=Decimal('3000.00'),
            status=NegotiationStatus.OPEN
        )

    def test_producer_can_move_own_card(self):
        '''Producer can move their own negotiation cards.'''
        moved_neg, movement = CRMService.move_negotiation(
            negotiation_id=self.neg_pedro.id,
            to_stage_id=self.stage2.id,
            user=self.producer1,
            tenant=self.tenant1
        )
        self.assertEqual(moved_neg.stage_id, self.stage2.id)
        self.assertEqual(movement.from_stage_id, self.stage1.id)
        self.assertEqual(movement.to_stage_id, self.stage2.id)
        self.assertEqual(movement.moved_by, self.producer1)

    def test_producer_blocked_from_moving_other_producer_card(self):
        '''Producer cannot move another producer's negotiation (RF-15 / Matrix).'''
        with self.assertRaises(PermissionDenied):
            CRMService.move_negotiation(
                negotiation_id=self.neg_mariana.id,
                to_stage_id=self.stage2.id,
                user=self.producer1,  # Pedro trying to move Mariana's card
                tenant=self.tenant1
            )

    def test_owner_can_move_any_producer_card(self):
        '''Owner has full permission to move any negotiation in tenant.'''
        moved_neg, movement = CRMService.move_negotiation(
            negotiation_id=self.neg_mariana.id,
            to_stage_id=self.stage2.id,
            user=self.owner1,
            tenant=self.tenant1
        )
        self.assertEqual(moved_neg.stage_id, self.stage2.id)
        self.assertEqual(movement.moved_by, self.owner1)

    def test_move_to_closed_stage_updates_status(self):
        '''Moving a card to a closed stage automatically marks WON or LOST.'''
        moved_neg, _ = CRMService.move_negotiation(
            negotiation_id=self.neg_pedro.id,
            to_stage_id=self.stage_won.id,
            user=self.owner1,
            tenant=self.tenant1
        )
        self.assertEqual(moved_neg.status, NegotiationStatus.WON)

        moved_lost, _ = CRMService.move_negotiation(
            negotiation_id=self.neg_mariana.id,
            to_stage_id=self.stage_lost.id,
            user=self.owner1,
            tenant=self.tenant1
        )
        self.assertEqual(moved_lost.status, NegotiationStatus.LOST)

    def test_funnel_metrics_calculation(self):
        '''Funnel metrics return correct total, counts, values, and win rates.'''
        # Move pedro to won
        CRMService.move_negotiation(
            negotiation_id=self.neg_pedro.id,
            to_stage_id=self.stage_won.id,
            user=self.owner1,
            tenant=self.tenant1
        )
        # Move mariana to lost
        CRMService.move_negotiation(
            negotiation_id=self.neg_mariana.id,
            to_stage_id=self.stage_lost.id,
            user=self.owner1,
            tenant=self.tenant1
        )

        metrics = CRMService.get_funnel_metrics(self.pipeline1, self.tenant1)
        self.assertEqual(metrics['total_negotiations'], 2)
        self.assertEqual(metrics['won_count'], 1)
        self.assertEqual(metrics['lost_count'], 1)
        self.assertEqual(metrics['win_rate'], 50.0)
        self.assertEqual(metrics['total_value'], Decimal('13000.00'))


class CRMViewTests(CRMBaseTestCase):
    '''
    Integration tests for HTTP Views (Kanban, Grid, Detail, Drag & Drop AJAX, and Stage Reorder).
    '''

    def setUp(self):
        super().setUp()
        self.neg = Negotiation.objects.create(
            tenant=self.tenant1,
            client=self.client1,
            pipeline=self.pipeline1,
            stage=self.stage1,
            producer=self.producer1,
            title='Oportunidade Teste View',
            value_amount=Decimal('7500.00'),
            status=NegotiationStatus.OPEN
        )

    def _login_with_tenant(self, client, user, tenant):
        client.login(email=user.email, password='Password123!')
        session = client.session
        session['active_tenant_id'] = str(tenant.id)
        session.save()

    def test_kanban_view_renders_stages_and_cards(self):
        '''Kanban renders stages and attached negotiation cards.'''
        client = HttpClient()
        self._login_with_tenant(client, self.owner1, self.tenant1)

        response = client.get(reverse('crm:kanban'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Funil Comercial Principal')
        self.assertContains(response, 'Oportunidade Teste View')
        self.assertContains(response, '7500')

    def test_grid_view_renders_and_filters(self):
        '''Grid view renders negotiations list with filtering.'''
        client = HttpClient()
        self._login_with_tenant(client, self.owner1, self.tenant1)

        response = client.get(reverse('crm:grid'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Oportunidade Teste View')

        # Filter by search
        response_filtered = client.get(reverse('crm:grid') + '?q=Teste')
        self.assertEqual(response_filtered.status_code, 200)
        self.assertContains(response_filtered, 'Oportunidade Teste View')

        response_empty = client.get(reverse('crm:grid') + '?q=Inexistente')
        self.assertEqual(response_empty.status_code, 200)
        self.assertNotContains(response_empty, 'Oportunidade Teste View')

    def test_drag_and_drop_ajax_endpoint_success(self):
        '''Drag & Drop endpoint moves stage via POST.'''
        client = HttpClient()
        self._login_with_tenant(client, self.producer1, self.tenant1)

        url = reverse('crm:negotiation_move', kwargs={'pk': self.neg.pk})
        response = client.post(
            url,
            data=json.dumps({'stage_id': self.stage2.pk}),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data.get('success'))
        self.assertEqual(data.get('new_stage_id'), self.stage2.pk)

    def test_drag_and_drop_ajax_endpoint_forbidden(self):
        '''Drag & Drop endpoint rejects unauthorized producer with 403.'''
        client = HttpClient()
        self._login_with_tenant(client, self.producer2, self.tenant1)

        url = reverse('crm:negotiation_move', kwargs={'pk': self.neg.pk})
        response = client.post(
            url,
            data=json.dumps({'stage_id': self.stage2.pk}),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 403)
        self.assertIn('error', response.json())

    def test_stage_reorder_view(self):
        '''Admin can reorder stages up and down.'''
        client = HttpClient()
        self._login_with_tenant(client, self.owner1, self.tenant1)

        # Reorder stage 2 up
        url = reverse('crm:stage_reorder', kwargs={'pk': self.stage2.pk})
        response = client.post(url, data={'direction': 'up'})
        self.assertEqual(response.status_code, 302)

        self.stage1.refresh_from_db()
        self.stage2.refresh_from_db()
        self.assertLess(self.stage2.order, self.stage1.order)

    def test_multi_tenant_isolation_view(self):
        '''User from Tenant 2 cannot access Tenant 1 negotiation detail (HTTP 404).'''
        client = HttpClient()
        self._login_with_tenant(client, self.owner2, self.tenant2)

        url = reverse('crm:negotiation_detail', kwargs={'pk': self.neg.pk})
        response = client.get(url)
        self.assertEqual(response.status_code, 404)
