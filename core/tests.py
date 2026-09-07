'''
Comprehensive unit and integration tests for Celery, RabbitMQ, Redis,
Worker/Beat architecture, Waits, Retries, Timeouts, and dj-celery-panel.
Covers Sprint 11 requirements and acceptance criteria.
'''

import os
from datetime import timedelta
from decimal import Decimal
from unittest.mock import MagicMock, patch
import yaml
from celery import current_app
from celery.exceptions import SoftTimeLimitExceeded
from django.conf import settings
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from config.celery import app as celery_app
from core.celery_base import SCSIBaseTask
from insurance.models import InsuranceBranch, Policy, PolicyStatus, Renewal, RenewalStatus
from insurance.tasks import check_upcoming_renewals_task
from insurers.models import Insurer
from clients.models import Client, PersonType
from notifications.models import Notification, NotificationType
from notifications.tasks import send_notification_task
from reports.models import ReportFormat, ReportJob, ReportJobStatus, ReportType
from reports.tasks import cleanup_expired_reports_task, generate_report_job_task
from tenants.models import Tenant, TenantMembership, TenantMembershipRole, TenantPlan

User = get_user_model()


class CeleryInfrastructureTestCase(TestCase):
    '''
    Tests for Celery application configuration, RabbitMQ broker, and Redis backend/cache.
    '''

    def test_celery_application_and_broker_configuration(self):
        '''
        Verifies Celery configuration adhering to ADR-005 and PRD Section 24.
        RabbitMQ as broker; Redis as result backend.
        '''
        self.assertEqual(celery_app.main, 'scsi')
        self.assertTrue(settings.CELERY_BROKER_URL.startswith('amqp://'))
        self.assertTrue(settings.CELERY_RESULT_BACKEND.startswith('redis://'))
        self.assertEqual(settings.CELERY_TIMEZONE, 'America/Sao_Paulo')
        self.assertTrue(settings.CELERY_ENABLE_UTC)
        self.assertIn('json', settings.CELERY_ACCEPT_CONTENT)
        self.assertEqual(settings.CELERY_TASK_SERIALIZER, 'json')
        self.assertEqual(settings.CELERY_RESULT_SERIALIZER, 'json')
        self.assertTrue(settings.CELERY_TASK_TRACK_STARTED)
        self.assertTrue(settings.CELERY_RESULT_EXTENDED)
        self.assertEqual(settings.CELERY_RESULT_EXPIRES, 86400)
        self.assertTrue(settings.CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP)

    def test_redis_cache_settings(self):
        '''
        Verifies Redis cache configuration with socket timeouts and key prefix.
        '''
        cache_config = settings.CACHES['default']
        self.assertEqual(cache_config['BACKEND'], 'django_redis.cache.RedisCache')
        self.assertTrue(cache_config['LOCATION'].startswith('redis://'))
        options = cache_config['OPTIONS']
        self.assertEqual(options['KEY_PREFIX'], 'scsi')
        self.assertEqual(options['SOCKET_CONNECT_TIMEOUT'], 5)
        self.assertEqual(options['SOCKET_TIMEOUT'], 5)
        self.assertTrue(options['RETRY_ON_TIMEOUT'])

    def test_timeouts_and_queue_routing(self):
        '''
        Verifies execution timeouts (PRD Section 24.3) and queue mappings.
        '''
        self.assertEqual(settings.CELERY_TASK_TIME_LIMIT, 300)       # 5 min hard limit
        self.assertEqual(settings.CELERY_TASK_SOFT_TIME_LIMIT, 240)  # 4 min soft limit

        # Default queue & specialized queues
        self.assertEqual(settings.CELERY_TASK_DEFAULT_QUEUE, 'default')
        self.assertIn('reports', settings.CELERY_TASK_QUEUES)
        self.assertIn('notifications', settings.CELERY_TASK_QUEUES)
        self.assertIn('ai', settings.CELERY_TASK_QUEUES)
        self.assertIn('periodic', settings.CELERY_TASK_QUEUES)

        # Route matching
        routes = settings.CELERY_TASK_ROUTES
        self.assertEqual(routes['reports.tasks.*']['queue'], 'reports')
        self.assertEqual(routes['notifications.tasks.*']['queue'], 'notifications')
        self.assertEqual(routes['ai.tasks.*']['queue'], 'ai')
        self.assertEqual(routes['insurance.tasks.*']['queue'], 'periodic')

    def test_celery_beat_schedule_configuration(self):
        '''
        Verifies periodic task schedules defined in Celery Beat (PRD Section 24.2).
        '''
        schedule = settings.CELERY_BEAT_SCHEDULE
        self.assertIn('daily-renewal-reminders', schedule)
        self.assertIn('daily-cleanup-expired-reports', schedule)

        renewal_job = schedule['daily-renewal-reminders']
        self.assertEqual(renewal_job['task'], 'insurance.tasks.check_upcoming_renewals_task')
        self.assertEqual(renewal_job['options']['queue'], 'periodic')

        cleanup_job = schedule['daily-cleanup-expired-reports']
        self.assertEqual(cleanup_job['task'], 'reports.tasks.cleanup_expired_reports_task')
        self.assertEqual(cleanup_job['options']['queue'], 'periodic')

    def test_task_autodiscovery(self):
        '''
        Verifies that Celery automatically discovers registered domain tasks across apps.
        '''
        celery_app.loader.import_default_modules()
        registered = celery_app.tasks.keys()

        self.assertIn('reports.tasks.generate_report_job_task', registered)
        self.assertIn('reports.tasks.cleanup_expired_reports_task', registered)
        self.assertIn('insurance.tasks.check_upcoming_renewals_task', registered)
        self.assertIn('notifications.tasks.send_notification_task', registered)


class CeleryResilienceAndTasksTestCase(TestCase):
    '''
    Tests for SCSIBaseTask, retries, jitter, backoff, timeouts, and periodic tasks.
    '''

    @classmethod
    def setUpTestData(cls):
        cls.tenant = Tenant.objects.create(
            name='Corretora Teste Celery',
            legal_name='Corretora Teste Celery Ltda',
            tax_id='99999999000199',
            slug='corretora-teste-celery',
            plan=TenantPlan.PRO,
            is_active=True
        )
        cls.user = User.objects.create_user(
            email='admin@celery.com.br',
            password='Password123!',
            first_name='Admin',
            last_name='Celery'
        )
        TenantMembership.objects.create(
            tenant=cls.tenant,
            user=cls.user,
            role=TenantMembershipRole.OWNER,
            is_active=True
        )
        cls.client_record = Client.objects.create(
            tenant=cls.tenant,
            person_type=PersonType.INDIVIDUAL,
            name='Segurado Celery',
            tax_id='12345678909',
            email='segurado@celery.com.br',
            is_active=True
        )
        cls.insurer = Insurer.objects.create(
            tenant=cls.tenant,
            name='Seguradora Celery',
            tax_id='11222333000144'
        )
        cls.branch = InsuranceBranch.objects.create(
            tenant=cls.tenant,
            name='Automóvel Celery'
        )

    def test_scsi_base_task_attributes(self):
        '''
        Verifies SCSIBaseTask default retry, exponential backoff, jitter, and timeout attributes.
        '''
        task = SCSIBaseTask()
        self.assertTrue(task.retry_backoff)
        self.assertTrue(task.retry_jitter)
        self.assertEqual(task.max_retries, 3)
        self.assertEqual(task.retry_backoff_max, 600)
        self.assertEqual(task.time_limit, 300)
        self.assertEqual(task.soft_time_limit, 240)

    def test_scsi_base_task_callbacks(self):
        '''
        Verifies lifecycle callbacks: on_retry, on_failure (with SoftTimeLimitExceeded), and on_success.
        '''
        task = SCSIBaseTask()
        task.name = 'test_task'

        with self.assertLogs('core.celery_base', level='WARNING') as log:
            task.on_retry(Exception('Network timeout'), 'test-task-id', (), {}, None)
            self.assertIn('falhou e foi reagendada', log.output[0])

        with self.assertLogs('core.celery_base', level='ERROR') as log:
            task.on_failure(SoftTimeLimitExceeded(), 'test-task-id', (), {}, None)
            self.assertIn('atingiu o tempo limite suave', log.output[0])

        with self.assertLogs('core.celery_base', level='INFO') as log:
            task.on_success('ok', 'test-task-id', (), {})
            self.assertIn('concluída com sucesso', log.output[0])

    def test_check_upcoming_renewals_task(self):
        '''
        Verifies periodic task check_upcoming_renewals_task:
        identifies expiring policies, creates pending Renewal records, and sends notifications.
        '''
        today = timezone.now().date()
        # Create policy expiring in 15 days
        policy = Policy.objects.create(
            tenant=self.tenant,
            client=self.client_record,
            insurer=self.insurer,
            branch=self.branch,
            policy_number='POL-RENEWAL-01',
            status=PolicyStatus.ACTIVE,
            start_date=today - timedelta(days=350),
            end_date=today + timedelta(days=15),
            premium_amount=Decimal('3000.00'),
            commission_amount=Decimal('300.00')
        )

        result = check_upcoming_renewals_task(days_ahead=30)
        self.assertEqual(result['status'], 'success')
        self.assertGreaterEqual(result['created_renewals'], 1)
        self.assertGreaterEqual(result['notifications_sent'], 1)

        # Verify Renewal record exists
        renewal = Renewal.objects.filter(policy=policy).first()
        self.assertIsNotNone(renewal)
        self.assertEqual(renewal.status, RenewalStatus.PENDING)
        self.assertEqual(renewal.target_date, policy.end_date)

        # Verify Notification exists
        notification = Notification.objects.filter(
            tenant=self.tenant,
            type=NotificationType.RENEWAL_ALERT
        ).first()
        self.assertIsNotNone(notification)
        self.assertIn('POL-RENEWAL-01', notification.title)

        # Idempotency: running the task a second time should NOT create duplicate renewals
        result2 = check_upcoming_renewals_task(days_ahead=30)
        self.assertEqual(result2['created_renewals'], 0)

    def test_cleanup_expired_reports_task(self):
        '''
        Verifies periodic cleanup task for old report jobs.
        '''
        old_date = timezone.now() - timedelta(days=40)
        job = ReportJob.objects.create(
            tenant=self.tenant,
            user=self.user,
            report_type=ReportType.POLICIES,
            export_format=ReportFormat.CSV,
            status=ReportJobStatus.COMPLETED
        )
        # Manually backdate created_at
        ReportJob.objects.filter(pk=job.pk).update(created_at=old_date)

        result = cleanup_expired_reports_task(days_retention=30)
        self.assertEqual(result['status'], 'success')
        self.assertGreaterEqual(result['cleaned_count'], 1)
        self.assertFalse(ReportJob.objects.filter(pk=job.pk).exists())

    def test_send_notification_task(self):
        '''
        Verifies asynchronous notification task execution.
        '''
        notification = Notification.objects.create(
            tenant=self.tenant,
            user=self.user,
            type=NotificationType.SYSTEM,
            title='Teste Celery',
            message='Mensagem de teste'
        )
        result = send_notification_task(notification.id)
        self.assertEqual(result['status'], 'delivered')

        # Test non-existent notification
        result_none = send_notification_task(999999)
        self.assertEqual(result_none['status'], 'not_found')


class WaitsAndComposeTestCase(TestCase):
    '''
    Tests for wait_for_services command, dj-celery-panel integration, and compose.yml topology.
    '''

    def test_wait_for_services_db(self):
        '''
        Verifies that wait_for_services succeeds when waiting for database.
        '''
        call_command('wait_for_services', service='db', timeout=10)

    @patch('django_redis.get_redis_connection')
    @patch('config.celery.app.connection_for_read')
    def test_wait_for_services_all_with_mocks(self, mock_kombu, mock_redis):
        '''
        Verifies wait_for_services --service=all when dependencies are mocked healthy.
        '''
        # Mock Redis ping
        mock_redis_client = MagicMock()
        mock_redis_client.ping.return_value = True
        mock_redis.return_value = mock_redis_client

        # Mock Kombu connection
        mock_conn = MagicMock()
        mock_conn.__enter__.return_value = mock_conn
        mock_kombu.return_value = mock_conn

        call_command('wait_for_services', service='all', timeout=10)
        mock_redis_client.ping.assert_called_once()
        mock_conn.connect.assert_called_once()

    def test_dj_celery_panel_integration(self):
        '''
        Verifies dj-celery-panel is in INSTALLED_APPS, registered in urls, and in Django Admin.
        '''
        self.assertIn('dj_control_room_base', settings.INSTALLED_APPS)
        self.assertIn('dj_celery_panel', settings.INSTALLED_APPS)

        panel_url = reverse('dj_celery_panel:index')
        self.assertEqual(panel_url, '/admin/celery/')

        # Verify CeleryPanelPlaceholder is registered in admin site
        from dj_celery_panel.models import CeleryPanelPlaceholder
        self.assertIn(CeleryPanelPlaceholder, admin.site._registry)

    def test_compose_yml_acceptance_criteria(self):
        '''
        Verifies Acceptance Criteria for Sprint 11:
        "Aceite: worker e beat nunca executam migrations e não estão em traefik_public."
        '''
        compose_path = os.path.join(settings.BASE_DIR, 'compose.yml')
        self.assertTrue(os.path.exists(compose_path), 'compose.yml deve existir.')

        with open(compose_path, 'r', encoding='utf-8') as f:
            data = yaml.safe_load(f)

        services = data.get('services', {})
        self.assertIn('celery_worker', services)
        self.assertIn('celery_beat', services)

        worker = services['celery_worker']
        beat = services['celery_beat']

        # 1. Networks validation: worker and beat must NOT be in traefik_public
        worker_networks = worker.get('networks', [])
        beat_networks = beat.get('networks', [])

        self.assertNotIn(
            'traefik_public',
            worker_networks,
            'CRÍTICO: celery_worker não pode estar na rede traefik_public!'
        )
        self.assertNotIn(
            'traefik_public',
            beat_networks,
            'CRÍTICO: celery_beat não pode estar na rede traefik_public!'
        )

        # They must be in internal and egress
        self.assertIn('scsi_v1_internal', worker_networks)
        self.assertIn('scsi_v1_egress', worker_networks)
        self.assertIn('scsi_v1_internal', beat_networks)
        self.assertIn('scsi_v1_egress', beat_networks)

        # 2. Command validation: worker and beat must NEVER execute migrations
        worker_cmd = worker.get('command', '')
        beat_cmd = beat.get('command', '')

        self.assertNotIn('migrate', worker_cmd, 'celery_worker nunca deve rodar migrations!')
        self.assertNotIn('migrate', beat_cmd, 'celery_beat nunca deve rodar migrations!')
        self.assertIn('celery', worker_cmd)
        self.assertIn('worker', worker_cmd)
        self.assertIn('celery', beat_cmd)
        self.assertIn('beat', beat_cmd)


class LandingPageTestCase(TestCase):
    '''
    Tests for Landing Page and Plan Cards (PRD RF-27, Sprint 16).
    '''

    def test_landing_page_renders_successfully(self):
        resp = self.client.get(reverse('landing'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Gestão Moderna e Inteligente para Corretoras de Seguros')
        self.assertContains(resp, 'Proposta de Valor')
        self.assertContains(resp, 'Planos & Preços')
        self.assertContains(resp, 'Criar Corretora no Plano Free')
        self.assertContains(resp, reverse('tenants:onboarding'))
        self.assertContains(resp, reverse('accounts:login'))

    def test_plans_display_only_free_active_and_others_coming_soon(self):
        resp = self.client.get(reverse('landing'))
        self.assertEqual(resp.status_code, 200)

        # Free plan must be enabled
        self.assertContains(resp, 'Plano Gratuito')
        self.assertContains(resp, 'R$ 0')
        self.assertContains(resp, 'Disponível Agora')

        # Pro and Enterprise must show "Em breve" and disabled CTA
        self.assertContains(resp, 'Plano Profissional')
        self.assertContains(resp, 'Plano Empresarial')
        self.assertContains(resp, 'Em breve')

        plans = resp.context['plans']
        self.assertEqual(len(plans), 3)

        free_plan = next(p for p in plans if p['id'] == 'free')
        self.assertTrue(free_plan['is_enabled'])

        pro_plan = next(p for p in plans if p['id'] == 'pro')
        self.assertFalse(pro_plan['is_enabled'])
        self.assertEqual(pro_plan['status_badge'], 'Em breve')

        ent_plan = next(p for p in plans if p['id'] == 'enterprise')
        self.assertFalse(ent_plan['is_enabled'])
        self.assertEqual(ent_plan['status_badge'], 'Em breve')

    def test_authenticated_user_sees_dashboard_link(self):
        user = get_user_model().objects.create_user(email='testlanding@corretora.com.br', password='Password123!')
        self.client.force_login(user)
        resp = self.client.get(reverse('landing'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Ir para o Dashboard')
        self.assertContains(resp, reverse('tenants:dashboard'))

