'''
Tests for notifications models, service, views, tasks, and context processor.
Sprint 15 — Notificações (PRD Section 19.23, 37.1–37.3, RF-23).
'''

from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from notifications.context_processors import notifications_context
from notifications.models import Notification, NotificationType
from notifications.services import NotificationService
from notifications.tasks import create_notification_task, send_notification_task
from insurance.models import InsuranceBranch, Policy, PolicyStatus, Renewal
from insurers.models import Insurer
from insurance.tasks import check_upcoming_renewals_task
from clients.models import Client
from tenants.models import Tenant, TenantMembership, TenantMembershipRole, TenantPlan

User = get_user_model()


class NotificationModelTestCase(TestCase):
    '''Tests for Notification model methods, properties, and icon styling.'''

    def setUp(self):
        self.tenant = Tenant.objects.create(
            name='Alpha Corretora',
            legal_name='Alpha Seguros Ltda',
            tax_id='11111111000101',
            slug='alpha-corretora',
            plan=TenantPlan.FREE,
            is_active=True
        )
        self.user = User.objects.create_user(
            email='user@alpha.com.br',
            password='Password123!',
            first_name='Lucas',
            last_name='Oliveira'
        )
        TenantMembership.objects.create(
            tenant=self.tenant,
            user=self.user,
            role=TenantMembershipRole.OWNER,
            is_active=True
        )

    def test_notification_str_and_properties(self):
        n = Notification.objects.create(
            tenant=self.tenant,
            user=self.user,
            type=NotificationType.AI_SUMMARY_READY,
            title='Resumo de Apólice',
            message='Resumo gerado com sucesso.',
            payload={'action_url': '/insurance/policies/1/'}
        )
        self.assertIn('Resumo de Apólice', str(n))
        self.assertIn('Não lida', str(n))
        self.assertFalse(n.is_read)
        self.assertEqual(n.get_action_url(), '/insurance/policies/1/')
        self.assertEqual(n.icon_name, 'solar:magic-stick-3-linear')
        self.assertIn('#4A90E2', n.icon_style_class)

        # Mark as read
        n.mark_as_read()
        self.assertTrue(n.is_read)
        self.assertIsNotNone(n.read_at)
        self.assertIn('Lida', str(n))

        # Mark as unread
        n.mark_as_unread()
        self.assertFalse(n.is_read)
        self.assertIsNone(n.read_at)

    def test_notification_action_url_fallback(self):
        n1 = Notification.objects.create(
            tenant=self.tenant,
            user=self.user,
            type=NotificationType.REPORT_READY,
            title='Relatório',
            message='Pronto',
            payload={'download_url': '/media/reports/relatorio.csv'}
        )
        self.assertEqual(n1.get_action_url(), '/media/reports/relatorio.csv')

        n2 = Notification.objects.create(
            tenant=self.tenant,
            user=self.user,
            type=NotificationType.SYSTEM,
            title='Aviso',
            message='Mensagem',
            payload={}
        )
        self.assertEqual(n2.get_action_url(), '')

    def test_all_notification_type_icons(self):
        types_to_check = [
            (NotificationType.REPORT_READY, 'solar:document-text-linear'),
            (NotificationType.REPORT_FAILED, 'solar:danger-circle-linear'),
            (NotificationType.AI_SUMMARY_READY, 'solar:magic-stick-3-linear'),
            (NotificationType.AI_SUMMARY_FAILED, 'solar:danger-circle-linear'),
            (NotificationType.TASK_COMPLETED, 'solar:check-circle-linear'),
            (NotificationType.RENEWAL_ALERT, 'solar:shield-warning-linear'),
            (NotificationType.SYSTEM, 'solar:bell-linear'),
        ]
        for n_type, expected_icon in types_to_check:
            n = Notification(type=n_type)
            self.assertEqual(n.icon_name, expected_icon)
            self.assertTrue(len(n.icon_style_class) > 0)


class NotificationServiceTestCase(TestCase):
    '''Tests for NotificationService logic and tenant scoping.'''

    def setUp(self):
        self.tenant_a = Tenant.objects.create(
            name='Tenant A',
            legal_name='Tenant A Ltda',
            tax_id='11111111000101',
            slug='tenant-a',
            plan=TenantPlan.FREE,
            is_active=True
        )
        self.tenant_b = Tenant.objects.create(
            name='Tenant B',
            legal_name='Tenant B Ltda',
            tax_id='22222222000102',
            slug='tenant-b',
            plan=TenantPlan.FREE,
            is_active=True
        )
        self.user_a = User.objects.create_user(email='a@test.com', password='Password123!')
        self.user_b = User.objects.create_user(email='b@test.com', password='Password123!')
        TenantMembership.objects.create(tenant=self.tenant_a, user=self.user_a, role=TenantMembershipRole.OWNER)
        TenantMembership.objects.create(tenant=self.tenant_b, user=self.user_b, role=TenantMembershipRole.OWNER)

    def test_notify_user_synchronous(self):
        n = NotificationService.notify_user(
            tenant=self.tenant_a,
            user=self.user_a,
            notification_type=NotificationType.TASK_COMPLETED,
            title='Job Concluído',
            message='Cálculo finalizado.',
            payload={'job_id': 42}
        )
        self.assertIsNotNone(n.id)
        self.assertEqual(n.tenant, self.tenant_a)
        self.assertEqual(n.user, self.user_a)
        self.assertEqual(n.type, NotificationType.TASK_COMPLETED)

    @patch('notifications.tasks.create_notification_task.delay')
    def test_notify_user_async_dispatch(self, mock_delay):
        NotificationService.notify_user(
            tenant=self.tenant_a,
            user=self.user_a,
            notification_type=NotificationType.SYSTEM,
            title='Notificação Async',
            message='Em segundo plano.',
            send_async=True
        )
        mock_delay.assert_called_once_with(
            tenant_id=self.tenant_a.id,
            user_id=self.user_a.id,
            notification_type=NotificationType.SYSTEM,
            title='Notificação Async',
            message='Em segundo plano.',
            payload={}
        )

    def test_get_user_notifications_filtering_and_tenant_isolation(self):
        NotificationService.notify_user(self.tenant_a, self.user_a, NotificationType.REPORT_READY, 'R1', 'M1')
        NotificationService.notify_user(self.tenant_a, self.user_a, NotificationType.AI_SUMMARY_READY, 'AI1', 'M2')
        n3 = NotificationService.notify_user(self.tenant_a, self.user_a, NotificationType.SYSTEM, 'S1', 'M3')
        n3.mark_as_read()

        # Notification for Tenant B
        NotificationService.notify_user(self.tenant_b, self.user_b, NotificationType.REPORT_READY, 'RB', 'MB')

        # Tenant A, user A: total 3, unread 2
        all_a = NotificationService.get_user_notifications(self.tenant_a, self.user_a)
        self.assertEqual(all_a.count(), 3)

        unread_a = NotificationService.get_user_notifications(self.tenant_a, self.user_a, unread_only=True)
        self.assertEqual(unread_a.count(), 2)

        type_filtered = NotificationService.get_user_notifications(
            self.tenant_a, self.user_a, notification_type=NotificationType.REPORT_READY
        )
        self.assertEqual(type_filtered.count(), 1)
        self.assertEqual(type_filtered.first().title, 'R1')

        # Tenant B should only see 1
        all_b = NotificationService.get_user_notifications(self.tenant_b, self.user_b)
        self.assertEqual(all_b.count(), 1)
        self.assertEqual(all_b.first().title, 'RB')

    def test_mark_all_as_read(self):
        NotificationService.notify_user(self.tenant_a, self.user_a, NotificationType.SYSTEM, 'A', '1')
        NotificationService.notify_user(self.tenant_a, self.user_a, NotificationType.SYSTEM, 'B', '2')

        count = NotificationService.mark_all_as_read(self.tenant_a, self.user_a)
        self.assertEqual(count, 2)
        self.assertEqual(NotificationService.get_user_notifications(self.tenant_a, self.user_a, unread_only=True).count(), 0)

    def test_mark_as_read_and_unread_service(self):
        n = NotificationService.notify_user(self.tenant_a, self.user_a, NotificationType.SYSTEM, 'A', '1')
        self.assertFalse(n.is_read)

        ok_read = NotificationService.mark_as_read(n.id, self.tenant_a, self.user_a)
        self.assertTrue(ok_read)
        n.refresh_from_db()
        self.assertTrue(n.is_read)

        ok_unread = NotificationService.mark_as_unread(n.id, self.tenant_a, self.user_a)
        self.assertTrue(ok_unread)
        n.refresh_from_db()
        self.assertFalse(n.is_read)

        # Cross-tenant access fails gracefully returning False
        fail = NotificationService.mark_as_read(n.id, self.tenant_b, self.user_b)
        self.assertFalse(fail)


class NotificationViewsTestCase(TestCase):
    '''Tests for Notification views (list, mark read, mark unread, and redirect).'''

    def setUp(self):
        self.tenant = Tenant.objects.create(
            name='Beta Corretora',
            legal_name='Beta Seguros Ltda',
            tax_id='33333333000103',
            slug='beta-corretora',
            plan=TenantPlan.FREE,
            is_active=True
        )
        self.user = User.objects.create_user(
            email='corretor@beta.com.br',
            password='Password123!',
            first_name='Mariana',
            last_name='Silva'
        )
        TenantMembership.objects.create(
            tenant=self.tenant,
            user=self.user,
            role=TenantMembershipRole.OWNER,
            is_active=True
        )
        self.client.force_login(self.user)

    def test_notification_list_view_renders(self):
        NotificationService.notify_user(self.tenant, self.user, NotificationType.REPORT_READY, 'Relatório Gerado', 'Concluído')
        NotificationService.notify_user(self.tenant, self.user, NotificationType.AI_SUMMARY_READY, 'IA Pronta', 'Resumo ok')

        resp = self.client.get(reverse('notifications:notification_list'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Notificações')
        self.assertContains(resp, 'Relatório Gerado')
        self.assertContains(resp, 'IA Pronta')
        self.assertEqual(resp.context['total_count'], 2)
        self.assertEqual(resp.context['unread_count'], 2)

    def test_notification_list_view_filtering(self):
        n1 = NotificationService.notify_user(self.tenant, self.user, NotificationType.REPORT_READY, 'R1', 'msg')
        n2 = NotificationService.notify_user(self.tenant, self.user, NotificationType.SYSTEM, 'S1', 'msg')
        n2.mark_as_read()

        # Unread filter
        resp_unread = self.client.get(reverse('notifications:notification_list') + '?filter=unread')
        self.assertEqual(resp_unread.status_code, 200)
        self.assertEqual(len(resp_unread.context['notifications']), 1)
        self.assertEqual(resp_unread.context['notifications'][0].id, n1.id)

        # Type filter
        resp_type = self.client.get(reverse('notifications:notification_list') + f'?type={NotificationType.SYSTEM}')
        self.assertEqual(resp_type.status_code, 200)
        self.assertEqual(len(resp_type.context['notifications']), 1)
        self.assertEqual(resp_type.context['notifications'][0].id, n2.id)

    def test_notification_mark_read_single_view(self):
        n = NotificationService.notify_user(self.tenant, self.user, NotificationType.SYSTEM, 'Teste', 'Msg')
        resp = self.client.post(reverse('notifications:notification_mark_read', kwargs={'pk': n.pk}))
        self.assertEqual(resp.status_code, 302)
        n.refresh_from_db()
        self.assertTrue(n.is_read)

    def test_notification_mark_read_ajax(self):
        n = NotificationService.notify_user(self.tenant, self.user, NotificationType.SYSTEM, 'Teste Ajax', 'Msg')
        resp = self.client.post(
            reverse('notifications:notification_mark_read', kwargs={'pk': n.pk}),
            HTTP_X_REQUESTED_WITH='XMLHttpRequest'
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), {'status': 'ok', 'read': True, 'id': n.id})
        n.refresh_from_db()
        self.assertTrue(n.is_read)

    def test_notification_mark_unread_view(self):
        n = NotificationService.notify_user(self.tenant, self.user, NotificationType.SYSTEM, 'Teste Unread', 'Msg')
        n.mark_as_read()
        self.assertTrue(n.is_read)

        resp = self.client.post(reverse('notifications:notification_mark_unread', kwargs={'pk': n.pk}))
        self.assertEqual(resp.status_code, 302)
        n.refresh_from_db()
        self.assertFalse(n.is_read)

    def test_notification_mark_unread_ajax(self):
        n = NotificationService.notify_user(self.tenant, self.user, NotificationType.SYSTEM, 'Teste Unread Ajax', 'Msg')
        n.mark_as_read()
        self.assertTrue(n.is_read)

        resp = self.client.post(
            reverse('notifications:notification_mark_unread', kwargs={'pk': n.pk}),
            HTTP_X_REQUESTED_WITH='XMLHttpRequest'
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), {'status': 'ok', 'read': False, 'id': n.id})
        n.refresh_from_db()
        self.assertFalse(n.is_read)

    def test_notification_click_redirect_view(self):
        n = NotificationService.notify_user(
            self.tenant,
            self.user,
            NotificationType.REPORT_READY,
            'Relatório CSV',
            'Disponível para download',
            payload={'download_url': '/reports/download/test.csv'}
        )
        self.assertFalse(n.is_read)

        resp = self.client.get(reverse('notifications:notification_go', kwargs={'pk': n.pk}))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.url, '/reports/download/test.csv')
        n.refresh_from_db()
        self.assertTrue(n.is_read)

    def test_notification_click_redirect_fallback_when_no_url(self):
        n = NotificationService.notify_user(
            self.tenant,
            self.user,
            NotificationType.SYSTEM,
            'Aviso sem link',
            'Apenas informativo'
        )
        resp = self.client.get(reverse('notifications:notification_go', kwargs={'pk': n.pk}))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.url, reverse('notifications:notification_list'))
        n.refresh_from_db()
        self.assertTrue(n.is_read)


class NotificationTasksAndContextTestCase(TestCase):
    '''Tests for Celery tasks and context processor.'''

    def setUp(self):
        self.tenant = Tenant.objects.create(
            name='Gamma Corretora',
            legal_name='Gamma Seguros Ltda',
            tax_id='44444444000104',
            slug='gamma-corretora',
            plan=TenantPlan.FREE,
            is_active=True
        )
        self.user = User.objects.create_user(
            email='admin@gamma.com.br',
            password='Password123!',
            first_name='Carlos',
            last_name='Ferreira'
        )
        TenantMembership.objects.create(
            tenant=self.tenant,
            user=self.user,
            role=TenantMembershipRole.OWNER,
            is_active=True
        )

    def test_create_notification_task(self):
        res = create_notification_task(
            tenant_id=self.tenant.id,
            user_id=self.user.id,
            notification_type=NotificationType.TASK_COMPLETED,
            title='Tarefa Async',
            message='Operação assíncrona terminada com sucesso.',
            payload={'task_name': 'backup'}
        )
        self.assertEqual(res['status'], 'created')
        n = Notification.objects.get(id=res['notification_id'])
        self.assertEqual(n.title, 'Tarefa Async')
        self.assertEqual(n.payload['task_name'], 'backup')

    def test_send_notification_task(self):
        n = NotificationService.notify_user(self.tenant, self.user, NotificationType.SYSTEM, 'Teste Log', 'Msg')
        res = send_notification_task(notification_id=n.id)
        self.assertEqual(res['status'], 'delivered')
        self.assertEqual(res['notification_id'], n.id)

    def test_notifications_context_processor(self):
        NotificationService.notify_user(self.tenant, self.user, NotificationType.SYSTEM, 'N1', 'M1')
        NotificationService.notify_user(self.tenant, self.user, NotificationType.SYSTEM, 'N2', 'M2')

        class MockRequest:
            def __init__(self, tenant, user):
                self.tenant = tenant
                self.user = user

        request = MockRequest(self.tenant, self.user)
        ctx = notifications_context(request)
        self.assertEqual(ctx['unread_notifications_count'], 2)
        self.assertEqual(len(ctx['recent_notifications']), 2)


class NotificationInsuranceIntegrationTestCase(TestCase):
    '''Tests for insurance renewal alerts integrating with notifications.'''

    def setUp(self):
        self.tenant = Tenant.objects.create(
            name='Delta Corretora',
            legal_name='Delta Seguros Ltda',
            tax_id='55555555000105',
            slug='delta-corretora',
            plan=TenantPlan.FREE,
            is_active=True
        )
        self.user = User.objects.create_user(
            email='agente@delta.com.br',
            password='Password123!',
            first_name='Roberta',
            last_name='Santos'
        )
        TenantMembership.objects.create(
            tenant=self.tenant,
            user=self.user,
            role=TenantMembershipRole.OWNER,
            is_active=True
        )
        self.client_entity = Client.objects.create(
            tenant=self.tenant,
            name='Cliente Segurado',
            tax_id='12345678900'
        )
        self.insurer = Insurer.objects.create(
            tenant=self.tenant,
            name='Porto Seguro'
        )
        self.branch = InsuranceBranch.objects.create(
            tenant=self.tenant,
            name='Automóvel'
        )
        today = timezone.now().date()
        self.policy = Policy.objects.create(
            tenant=self.tenant,
            client=self.client_entity,
            insurer=self.insurer,
            branch=self.branch,
            policy_number='POL-RENEW-1234',
            start_date=today - timezone.timedelta(days=340),
            end_date=today + timezone.timedelta(days=15),
            status=PolicyStatus.ACTIVE,
            premium_amount=1500.00
        )

    def test_renewal_task_triggers_renewal_alert_notification(self):
        result = check_upcoming_renewals_task(days_ahead=30)
        self.assertEqual(result['created_renewals'], 1)
        self.assertEqual(result['notifications_sent'], 1)

        notification = Notification.objects.filter(
            tenant=self.tenant,
            user=self.user,
            type=NotificationType.RENEWAL_ALERT
        ).first()
        self.assertIsNotNone(notification)
        self.assertIn('POL-RENEW-1234', notification.title)
        self.assertIn('Automóvel', notification.message)
        self.assertIn('/insurance/policies/', notification.get_action_url())

