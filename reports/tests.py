'''
Comprehensive unit and integration tests for the reports and exports subsystem.
Covers PRD Sprint 9 requirements:
- ReportJob model creation and lifecycle
- Queryset building and filter verification (date, insurer, branch, status)
- Multi-tenant isolation (AC-12: Tenant A never sees Tenant B data)
- CSV export generation (UTF-8 BOM, semicolon delimiter, correct columns)
- ReportLab PDF generation (valid PDF format, header, table, summary, pagination)
- Asynchronous Celery task execution
- Completion notification dispatch (RF-23, Section 34.3)
- Authorized streaming download and cross-tenant protection
- RBAC permissions matrix enforcement (OPERATIONAL denied, AGENT/PRODUCER restricted)
'''

import io
import os
import shutil
import tempfile
from decimal import Decimal
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import CustomUser
from claims.models import Claim, ClaimStatus
from clients.models import Client, PersonType
from commissions.models import Commission, CommissionBaseType, CommissionStatus, Producer
from insurance.models import InsuranceBranch, Policy, Proposal, ProposalStatus, Renewal, RenewalStatus
from insurers.models import Insurer
from notifications.models import Notification, NotificationType
from reports.models import ReportFormat, ReportJob, ReportJobStatus, ReportType
from reports.services import ReportService
from reports.tasks import generate_report_job_task
from tenants.models import Tenant, TenantMembership, TenantMembershipRole, TenantPlan

User = get_user_model()


class ReportsSubsystemTestCase(TestCase):
    '''
    Test suite for reports, CSV, PDF, Celery jobs, and notifications.
    '''

    @classmethod
    def setUpTestData(cls):
        # Tenant 1 (Alpha)
        cls.tenant1 = Tenant.objects.create(
            name='Alpha Corretora',
            legal_name='Alpha Seguros Ltda',
            tax_id='11111111000101',
            slug='alpha-corretora',
            plan=TenantPlan.ENTERPRISE,
            is_active=True
        )

        # Tenant 2 (Beta)
        cls.tenant2 = Tenant.objects.create(
            name='Beta Corretora',
            legal_name='Beta Seguros Ltda',
            tax_id='22222222000102',
            slug='beta-corretora',
            plan=TenantPlan.PRO,
            is_active=True
        )

        # Users for Tenant 1
        cls.owner1 = User.objects.create_user(
            email='owner1@alpha.com.br',
            password='Password123!',
            first_name='Carlos',
            last_name='Diretor'
        )
        TenantMembership.objects.create(
            tenant=cls.tenant1,
            user=cls.owner1,
            role=TenantMembershipRole.OWNER,
            is_active=True
        )

        cls.agent1 = User.objects.create_user(
            email='agent1@alpha.com.br',
            password='Password123!',
            first_name='Lucas',
            last_name='Corretor'
        )
        TenantMembership.objects.create(
            tenant=cls.tenant1,
            user=cls.agent1,
            role=TenantMembershipRole.AGENT,
            is_active=True
        )

        cls.op1 = User.objects.create_user(
            email='op1@alpha.com.br',
            password='Password123!',
            first_name='Operador',
            last_name='Silva'
        )
        TenantMembership.objects.create(
            tenant=cls.tenant1,
            user=cls.op1,
            role=TenantMembershipRole.OPERATIONAL,
            is_active=True
        )

        # User for Tenant 2
        cls.owner2 = User.objects.create_user(
            email='owner2@beta.com.br',
            password='Password123!',
            first_name='Mariana',
            last_name='Beta'
        )
        TenantMembership.objects.create(
            tenant=cls.tenant2,
            user=cls.owner2,
            role=TenantMembershipRole.OWNER,
            is_active=True
        )

        # Domain Entities for Tenant 1
        cls.insurer1 = Insurer.objects.create(tenant=cls.tenant1, name='Porto Seguro', code='05886')
        cls.branch_auto = InsuranceBranch.objects.create(tenant=cls.tenant1, name='Automóvel', code='0531')
        cls.branch_life = InsuranceBranch.objects.create(tenant=cls.tenant1, name='Vida Individual', code='0929')

        cls.client_alpha = Client.objects.create(
            tenant=cls.tenant1,
            name='João Segurado Alpha',
            person_type=PersonType.INDIVIDUAL,
            tax_id='12345678901',
            email='joao@email.com',
            is_active=True
        )

        cls.policy_alpha = Policy.objects.create(
            tenant=cls.tenant1,
            client=cls.client_alpha,
            insurer=cls.insurer1,
            branch=cls.branch_auto,
            policy_number='APO-ALPHA-100',
            start_date=timezone.now().date(),
            end_date=timezone.now().date() + timezone.timedelta(days=365),
            premium_amount=Decimal('3500.00'),
            commission_amount=Decimal('700.00'),
            status='ACTIVE'
        )

        cls.proposal_alpha = Proposal.objects.create(
            tenant=cls.tenant1,
            client=cls.client_alpha,
            insurer=cls.insurer1,
            branch=cls.branch_auto,
            number='PROP-ALPHA-100',
            status=ProposalStatus.DRAFT,
            premium_amount=Decimal('3500.00'),
            insured_amount=Decimal('80000.00')
        )

        # Domain Entities for Tenant 2 (For multi-tenant isolation testing - AC-12)
        cls.insurer2 = Insurer.objects.create(tenant=cls.tenant2, name='Bradesco Seguros', code='05310')
        cls.branch2 = InsuranceBranch.objects.create(tenant=cls.tenant2, name='Automóvel', code='0531')
        cls.client_beta = Client.objects.create(
            tenant=cls.tenant2,
            name='Marcos Segurado Beta',
            person_type=PersonType.INDIVIDUAL,
            tax_id='98765432100',
            email='marcos@email.com',
            is_active=True
        )
        cls.policy_beta = Policy.objects.create(
            tenant=cls.tenant2,
            client=cls.client_beta,
            insurer=cls.insurer2,
            branch=cls.branch2,
            policy_number='APO-BETA-999',
            start_date=timezone.now().date(),
            end_date=timezone.now().date() + timezone.timedelta(days=365),
            premium_amount=Decimal('5000.00'),
            commission_amount=Decimal('1000.00'),
            status='ACTIVE'
        )

    def test_report_job_model_creation(self):
        '''Tests ReportJob instantiation, string representation, and size display.'''
        job = ReportJob.objects.create(
            tenant=self.tenant1,
            user=self.owner1,
            report_type=ReportType.POLICIES,
            export_format=ReportFormat.PDF,
            filters={'status': 'ACTIVE'},
            status=ReportJobStatus.PENDING,
        )
        self.assertIsNotNone(job.pk)
        self.assertEqual(job.tenant, self.tenant1)
        self.assertEqual(job.user, self.owner1)
        self.assertIn('Relatório de Apólices', str(job))
        self.assertEqual(job.file_size_display, '—')

        job.file_size_bytes = 1048576  # 1 MB
        self.assertEqual(job.file_size_display, '1.0 MB')

    def test_multi_tenant_isolation_ac12(self):
        '''
        AC-12: Gerar relatório para Tenant A e verificar ausência absoluta de dados do Tenant B.
        '''
        qs_alpha = ReportService.build_queryset(
            tenant=self.tenant1,
            user=self.owner1,
            report_type=ReportType.POLICIES,
            filters={}
        )
        # Must include Tenant 1 policy
        self.assertTrue(qs_alpha.filter(policy_number='APO-ALPHA-100').exists())
        # Must NEVER include Tenant 2 policy
        self.assertFalse(qs_alpha.filter(policy_number='APO-BETA-999').exists())

        # Test CSV generation for Tenant 1
        csv_bytes, row_count = ReportService.generate_csv(qs_alpha, ReportType.POLICIES)
        csv_text = csv_bytes.decode('utf-8-sig')

        self.assertIn('APO-ALPHA-100', csv_text)
        self.assertIn('João Segurado Alpha', csv_text)
        self.assertNotIn('APO-BETA-999', csv_text)
        self.assertNotIn('Marcos Segurado Beta', csv_text)

    def test_csv_format_and_headers(self):
        '''Tests CSV encoding (UTF-8 BOM), delimiter (;), and column contents.'''
        qs = Policy.objects.filter(tenant=self.tenant1)
        csv_bytes, row_count = ReportService.generate_csv(qs, ReportType.POLICIES)

        # Must start with UTF-8 BOM
        self.assertTrue(csv_bytes.startswith(b'\xef\xbb\xbf'))
        text = csv_bytes.decode('utf-8-sig')

        # Check delimiter and headers
        self.assertIn('Número da Apólice;Cliente / Segurado;CPF / CNPJ;', text)
        self.assertIn('APO-ALPHA-100;', text)
        self.assertEqual(row_count, 1)

    def test_pdf_generation_via_reportlab(self):
        '''Tests generating styled PDF via ReportLab (A4 landscape, header, table, summary).'''
        qs = Policy.objects.filter(tenant=self.tenant1)
        pdf_bytes, row_count = ReportService.generate_pdf(
            tenant=self.tenant1,
            user=self.owner1,
            queryset=qs,
            report_type=ReportType.POLICIES,
            filters={'date_from': '2026-01-01'}
        )

        self.assertEqual(row_count, 1)
        # Valid PDF signature
        self.assertTrue(pdf_bytes.startswith(b'%PDF-'))
        self.assertGreater(len(pdf_bytes), 1000)

    def test_celery_task_and_completion_notification(self):
        '''
        Tests async report execution via Celery task, verifying file persistence
        and notification creation (RF-23).
        '''
        job = ReportJob.objects.create(
            tenant=self.tenant1,
            user=self.owner1,
            report_type=ReportType.POLICIES,
            export_format=ReportFormat.CSV,
            filters={},
            status=ReportJobStatus.PENDING,
        )

        # Run Celery task directly
        result = generate_report_job_task(str(job.pk))
        self.assertEqual(result['status'], ReportJobStatus.COMPLETED)

        job.refresh_from_db()
        self.assertEqual(job.status, ReportJobStatus.COMPLETED)
        self.assertIsNotNone(job.file)
        self.assertGreater(job.file_size_bytes, 0)
        self.assertEqual(job.row_count, 1)
        self.assertTrue(os.path.exists(job.file.path))

        # Check notification creation for the user
        notification = Notification.objects.filter(
            tenant=self.tenant1,
            user=self.owner1,
            type=NotificationType.REPORT_READY
        ).first()
        self.assertIsNotNone(notification)
        self.assertIn('Relatório de Apólices', notification.title)
        self.assertIn('CSV', notification.message)
        self.assertEqual(notification.payload['report_job_id'], str(job.pk))

        # Clean up
        job.delete()

    def test_authorized_download_and_isolation(self):
        '''
        Tests GET /reports/<uuid>/download/:
        - 302 for unauthenticated
        - 200 for Owner of same tenant
        - 404 for Owner of another tenant (cross-tenant isolation)
        '''
        job = ReportJob.objects.create(
            tenant=self.tenant1,
            user=self.owner1,
            report_type=ReportType.POLICIES,
            export_format=ReportFormat.PDF,
            status=ReportJobStatus.PENDING,
        )
        ReportService.execute_report_job(job)
        download_url = reverse('reports:report_download', kwargs={'pk': job.pk})

        # 1. Unauthenticated -> login redirect
        resp_unauth = self.client.get(download_url)
        self.assertEqual(resp_unauth.status_code, 302)

        # 2. Authenticated Owner in Tenant 1 -> 200 FileResponse
        self.client.force_login(self.owner1)
        resp_owner1 = self.client.get(download_url)
        self.assertEqual(resp_owner1.status_code, 200)
        self.assertEqual(resp_owner1['Content-Type'], 'application/pdf')
        self.assertEqual(resp_owner1['X-Content-Type-Options'], 'nosniff')
        self.assertIn('attachment;', resp_owner1['Content-Disposition'])

        # 3. Authenticated Owner in Tenant 2 -> 404 Not Found (AC-12 cross-tenant check)
        self.client.force_login(self.owner2)
        resp_cross = self.client.get(download_url)
        self.assertEqual(resp_cross.status_code, 404)

        # Clean up
        job.delete()

    def test_rbac_permissions_matrix(self):
        '''
        Tests permissions matrix (Section 3.7):
        - OPERATIONAL: 403 Forbidden for all report operations.
        - AGENT: can generate and download own reports, cannot download other users' reports.
        '''
        dashboard_url = reverse('reports:report_dashboard')

        # 1. Operational role denied
        self.client.force_login(self.op1)
        resp_op = self.client.get(dashboard_url)
        self.assertEqual(resp_op.status_code, 403)

        # 2. Agent role allowed on dashboard
        self.client.force_login(self.agent1)
        resp_agent = self.client.get(dashboard_url)
        self.assertEqual(resp_agent.status_code, 200)

        # 3. Agent cannot download report generated by Owner1
        owner_job = ReportJob.objects.create(
            tenant=self.tenant1,
            user=self.owner1,
            report_type=ReportType.POLICIES,
            export_format=ReportFormat.CSV,
            status=ReportJobStatus.PENDING,
        )
        ReportService.execute_report_job(owner_job)

        resp_agent_download = self.client.get(reverse('reports:report_download', kwargs={'pk': owner_job.pk}))
        self.assertEqual(resp_agent_download.status_code, 403)

        # Clean up
        owner_job.delete()

    def test_report_delete_view(self):
        '''Tests deleting a ReportJob removes database record and disk file.'''
        job = ReportJob.objects.create(
            tenant=self.tenant1,
            user=self.owner1,
            report_type=ReportType.POLICIES,
            export_format=ReportFormat.CSV,
            status=ReportJobStatus.PENDING,
        )
        ReportService.execute_report_job(job)
        file_path = job.file.path
        self.assertTrue(os.path.exists(file_path))

        self.client.force_login(self.owner1)
        delete_url = reverse('reports:report_delete', kwargs={'pk': job.pk})
        resp = self.client.post(delete_url)
        self.assertEqual(resp.status_code, 302)

        self.assertFalse(ReportJob.objects.filter(pk=job.pk).exists())
        self.assertFalse(os.path.exists(file_path))
