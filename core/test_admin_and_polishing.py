'''
Tests for Sprint 17: Django Admin Configuration, Multi-Tenant Scoping,
dj-celery-panel integration, custom error pages, and UI/UX polishing.
'''

from decimal import Decimal
from django.conf import settings
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse


from accounts.admin import CustomUserAdmin
from ai.admin import AIConversationAdmin, AIMessageAdmin
from ai.models import AIConversation, AIMessage
from base.admin import TenantModelAdmin
from claims.admin import ClaimAdmin
from claims.models import Claim, ClaimStatus
from clients.admin import ClientAdmin
from clients.models import Client, PersonType
from commissions.admin import CommissionAdmin
from commissions.models import Commission, CommissionStatus
from core.views import page_not_found_view, permission_denied_view, server_error_view
from crm.admin import NegotiationAdmin, PipelineAdmin, PipelineStageAdmin
from crm.models import Negotiation, NegotiationStatus, Pipeline, PipelineStage
from files.admin import AttachmentAdmin
from files.models import Attachment
from insurance.admin import InsuranceBranchAdmin, PolicyAdmin, ProposalAdmin
from insurance.models import CoveredItem, InsuranceBranch, Policy, PolicyStatus, Proposal, ProposalStatus
from insurers.admin import InsurerAdmin

from insurers.models import Insurer
from notifications.admin import NotificationAdmin
from notifications.models import Notification, NotificationType
from reports.admin import ReportJobAdmin
from reports.models import ReportFormat, ReportJob, ReportJobStatus, ReportType
from tenants.admin import TenantAdmin, TenantMembershipAdmin
from tenants.models import Tenant, TenantMembership, TenantMembershipRole, TenantPlan

User = get_user_model()


class AdminBrandingAndConfigTestCase(TestCase):
    '''
    Verifies Django Admin branding and titles configuration (PRD Section 26).
    '''

    def test_admin_titles_and_branding(self):
        self.assertEqual(admin.site.site_header, 'SCSI Digital — Administração')
        self.assertEqual(admin.site.site_title, 'SCSI Admin')
        self.assertEqual(admin.site.index_title, 'Painel de Controle e Gestão Multi-Tenant')
        self.assertEqual(admin.site.empty_value_display, '—')

    def test_admin_login_accessible(self):
        resp = self.client.get(reverse('admin:login'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'SCSI Digital — Administração')


class AdminDjCeleryPanelSecurityTestCase(TestCase):
    '''
    Verifies dj-celery-panel is integrated and protected strictly for technical superusers.
    '''

    def setUp(self):
        self.superuser = User.objects.create_superuser(
            email='techadmin@scsi.digital',
            password='AdminPassword123!',
            first_name='Super',
            last_name='User',
        )
        self.staff_user = User.objects.create_user(
            email='brokerstaff@corretora.com.br',
            password='StaffPassword123!',
            is_staff=True,
            is_superuser=False,
        )

    def test_celery_panel_settings_require_superuser(self):
        panel_settings = getattr(settings, 'DJ_CELERY_PANEL_SETTINGS', {})
        self.assertTrue(panel_settings.get('REQUIRE_SUPERUSER', False))

    def test_anonymous_redirected_from_celery_panel(self):
        resp = self.client.get('/admin/celery/')
        self.assertEqual(resp.status_code, 302)
        self.assertIn('/admin/login/', resp['Location'])

    def test_non_superuser_staff_denied_access_to_celery_panel(self):
        self.client.force_login(self.staff_user)
        resp = self.client.get('/admin/celery/')
        self.assertEqual(resp.status_code, 403)

    def test_superuser_allowed_access_to_celery_panel(self):
        self.client.force_login(self.superuser)
        resp = self.client.get('/admin/celery/')
        # dj-celery-panel returns 200 (or redirect if broker unreachable in test, but not 403)
        self.assertIn(resp.status_code, [200, 302])


class AdminTenantScopingTestCase(TestCase):
    '''
    Verifies strict multi-tenant isolation across all ModelAdmin querysets,
    form foreign key choices, and save validations.
    '''

    def setUp(self):
        self.factory = RequestFactory()

        # 1. Tenants
        self.tenant_a = Tenant.objects.create(
            name='Corretora Alpha',
            legal_name='Alpha Seguros Ltda',
            tax_id='83.670.368/0001-74',
            slug='corretora-alpha',
            plan=TenantPlan.FREE,
        )
        self.tenant_b = Tenant.objects.create(
            name='Corretora Beta',
            legal_name='Beta Corretora Ltda',
            tax_id='45.748.241/0001-57',
            slug='corretora-beta',
            plan=TenantPlan.FREE,
        )

        # 2. Users
        self.superuser = User.objects.create_superuser(
            email='superuser@scsi.digital',
            password='Password123!',
        )
        self.staff_a = User.objects.create_user(
            email='staff.alpha@alpha.com.br',
            password='Password123!',
            is_staff=True,
            is_superuser=False,
        )
        self.staff_b = User.objects.create_user(
            email='staff.beta@beta.com.br',
            password='Password123!',
            is_staff=True,
            is_superuser=False,
        )

        TenantMembership.objects.create(
            user=self.staff_a,
            tenant=self.tenant_a,
            role=TenantMembershipRole.ADMIN,
        )
        TenantMembership.objects.create(
            user=self.staff_b,
            tenant=self.tenant_b,
            role=TenantMembershipRole.ADMIN,
        )

        # 3. Domain Entities for Tenant A
        self.client_a = Client.objects.create(
            tenant=self.tenant_a,
            name='Cliente Alpha',
            person_type=PersonType.INDIVIDUAL,
            tax_id='123.456.789-01',
        )
        self.insurer_a = Insurer.objects.create(
            tenant=self.tenant_a,
            name='Seguradora Alpha',
            code='ALPHA-01',
        )
        self.branch_a = InsuranceBranch.objects.create(
            tenant=self.tenant_a,
            name='Auto Alpha',
            code='AUTO-A',
        )
        self.proposal_a = Proposal.objects.create(
            tenant=self.tenant_a,
            client=self.client_a,
            insurer=self.insurer_a,
            branch=self.branch_a,
            number='PROP-A-100',
            status=ProposalStatus.DRAFT,
            premium_amount=Decimal('1500.00'),
        )
        self.policy_a = Policy.objects.create(
            tenant=self.tenant_a,
            client=self.client_a,
            insurer=self.insurer_a,
            branch=self.branch_a,
            policy_number='POL-A-100',
            status=PolicyStatus.ACTIVE,
            start_date='2026-01-01',
            end_date='2027-01-01',
            premium_amount=Decimal('1500.00'),
        )
        self.item_a = CoveredItem.objects.create(
            tenant=self.tenant_a,
            policy=self.policy_a,
            description='Veículo Alpha Placa ABC-1234',
        )
        self.claim_a = Claim.objects.create(
            tenant=self.tenant_a,
            policy=self.policy_a,
            covered_item=self.item_a,
            description='Colisão traseira no trânsito',
            claim_number='CLM-A-100',
            status=ClaimStatus.OPEN,
            event_date='2026-06-01',
            amount=Decimal('500.00'),
        )

        self.pipeline_a = Pipeline.objects.create(
            tenant=self.tenant_a,
            name='Funil Alpha',
            is_default=True,
        )
        self.stage_a = PipelineStage.objects.create(
            pipeline=self.pipeline_a,
            name='Qualificação A',
            order=1,
        )
        self.negotiation_a = Negotiation.objects.create(
            tenant=self.tenant_a,
            client=self.client_a,
            pipeline=self.pipeline_a,
            stage=self.stage_a,
            title='Negócio Alpha',
            status=NegotiationStatus.OPEN,
            value_amount=Decimal('3000.00'),
        )
        self.commission_a = Commission.objects.create(
            tenant=self.tenant_a,
            policy=self.policy_a,
            source_amount=Decimal('1500.00'),
            percentage=Decimal('10.00'),
            commission_amount=Decimal('150.00'),
            status=CommissionStatus.PENDING,
        )
        self.notification_a = Notification.objects.create(
            tenant=self.tenant_a,
            user=self.staff_a,
            type=NotificationType.SYSTEM,
            title='Notificação Alpha',
            message='Conteúdo Alpha',
        )
        self.ai_conversation_a = AIConversation.objects.create(
            tenant=self.tenant_a,
            user=self.staff_a,
            title='Conversa Alpha',
        )
        self.ai_message_a = AIMessage.objects.create(
            conversation=self.ai_conversation_a,
            role='user',
            content='Olá Alpha',
        )

        # 4. Domain Entities for Tenant B
        self.client_b = Client.objects.create(
            tenant=self.tenant_b,
            name='Cliente Beta',
            person_type=PersonType.INDIVIDUAL,
            tax_id='987.654.321-09',
        )
        self.insurer_b = Insurer.objects.create(
            tenant=self.tenant_b,
            name='Seguradora Beta',
            code='BETA-01',
        )
        self.branch_b = InsuranceBranch.objects.create(
            tenant=self.tenant_b,
            name='Auto Beta',
            code='AUTO-B',
        )
        self.proposal_b = Proposal.objects.create(
            tenant=self.tenant_b,
            client=self.client_b,
            insurer=self.insurer_b,
            branch=self.branch_b,
            number='PROP-B-200',
            status=ProposalStatus.DRAFT,
            premium_amount=Decimal('2500.00'),
        )
        self.policy_b = Policy.objects.create(
            tenant=self.tenant_b,
            client=self.client_b,
            insurer=self.insurer_b,
            branch=self.branch_b,
            policy_number='POL-B-200',
            status=PolicyStatus.ACTIVE,
            start_date='2026-02-01',
            end_date='2027-02-01',
            premium_amount=Decimal('2500.00'),
        )
        self.item_b = CoveredItem.objects.create(
            tenant=self.tenant_b,
            policy=self.policy_b,
            description='Veículo Beta Placa XYZ-9876',
        )
        self.claim_b = Claim.objects.create(
            tenant=self.tenant_b,
            policy=self.policy_b,
            covered_item=self.item_b,
            description='Abalroamento lateral',
            claim_number='CLM-B-200',
            status=ClaimStatus.OPEN,
            event_date='2026-07-01',
            amount=Decimal('800.00'),
        )


        self.pipeline_b = Pipeline.objects.create(
            tenant=self.tenant_b,
            name='Funil Beta',
            is_default=True,
        )
        self.stage_b = PipelineStage.objects.create(
            pipeline=self.pipeline_b,
            name='Qualificação B',
            order=1,
        )
        self.negotiation_b = Negotiation.objects.create(
            tenant=self.tenant_b,
            client=self.client_b,
            pipeline=self.pipeline_b,
            stage=self.stage_b,
            title='Negócio Beta',
            status=NegotiationStatus.OPEN,
            value_amount=Decimal('4000.00'),
        )
        self.commission_b = Commission.objects.create(
            tenant=self.tenant_b,
            policy=self.policy_b,
            source_amount=Decimal('2500.00'),
            percentage=Decimal('12.00'),
            commission_amount=Decimal('300.00'),
            status=CommissionStatus.PENDING,
        )
        self.notification_b = Notification.objects.create(
            tenant=self.tenant_b,
            user=self.staff_b,
            type=NotificationType.SYSTEM,
            title='Notificação Beta',
            message='Conteúdo Beta',
        )
        self.ai_conversation_b = AIConversation.objects.create(
            tenant=self.tenant_b,
            user=self.staff_b,
            title='Conversa Beta',
        )
        self.ai_message_b = AIMessage.objects.create(
            conversation=self.ai_conversation_b,
            role='user',
            content='Olá Beta',
        )

    def _build_request(self, user, tenant=None):
        req = self.factory.get('/admin/')
        req.user = user
        req.tenant = tenant
        return req

    def test_client_admin_scoping(self):
        ma = ClientAdmin(Client, admin.site)
        req_a = self._build_request(self.staff_a, self.tenant_a)
        qs_a = ma.get_queryset(req_a)

        self.assertIn(self.client_a, qs_a)
        self.assertNotIn(self.client_b, qs_a)

        # Superuser sees both
        req_super = self._build_request(self.superuser)
        qs_super = ma.get_queryset(req_super)
        self.assertIn(self.client_a, qs_super)
        self.assertIn(self.client_b, qs_super)

    def test_proposal_and_policy_admin_scoping(self):
        proposal_ma = ProposalAdmin(Proposal, admin.site)
        policy_ma = PolicyAdmin(Policy, admin.site)

        req_a = self._build_request(self.staff_a, self.tenant_a)
        self.assertIn(self.proposal_a, proposal_ma.get_queryset(req_a))
        self.assertNotIn(self.proposal_b, proposal_ma.get_queryset(req_a))

        self.assertIn(self.policy_a, policy_ma.get_queryset(req_a))
        self.assertNotIn(self.policy_b, policy_ma.get_queryset(req_a))

    def test_crm_pipeline_and_stage_scoping(self):
        pipe_ma = PipelineAdmin(Pipeline, admin.site)
        stage_ma = PipelineStageAdmin(PipelineStage, admin.site)

        req_a = self._build_request(self.staff_a, self.tenant_a)
        self.assertIn(self.pipeline_a, pipe_ma.get_queryset(req_a))
        self.assertNotIn(self.pipeline_b, pipe_ma.get_queryset(req_a))

        # PipelineStage scopes through pipeline__tenant
        self.assertIn(self.stage_a, stage_ma.get_queryset(req_a))
        self.assertNotIn(self.stage_b, stage_ma.get_queryset(req_a))

    def test_ai_message_and_conversation_scoping(self):
        conv_ma = AIConversationAdmin(AIConversation, admin.site)
        msg_ma = AIMessageAdmin(AIMessage, admin.site)

        req_a = self._build_request(self.staff_a, self.tenant_a)
        self.assertIn(self.ai_conversation_a, conv_ma.get_queryset(req_a))
        self.assertNotIn(self.ai_conversation_b, conv_ma.get_queryset(req_a))

        self.assertIn(self.ai_message_a, msg_ma.get_queryset(req_a))
        self.assertNotIn(self.ai_message_b, msg_ma.get_queryset(req_a))

    def test_tenant_admin_and_membership_scoping(self):
        tenant_ma = TenantAdmin(Tenant, admin.site)
        membership_ma = TenantMembershipAdmin(TenantMembership, admin.site)

        req_a = self._build_request(self.staff_a, self.tenant_a)
        self.assertIn(self.tenant_a, tenant_ma.get_queryset(req_a))
        self.assertNotIn(self.tenant_b, tenant_ma.get_queryset(req_a))

        membership_a = TenantMembership.objects.get(user=self.staff_a)
        membership_b = TenantMembership.objects.get(user=self.staff_b)
        self.assertIn(membership_a, membership_ma.get_queryset(req_a))
        self.assertNotIn(membership_b, membership_ma.get_queryset(req_a))

    def test_custom_user_admin_scoping(self):
        user_ma = CustomUserAdmin(User, admin.site)
        req_a = self._build_request(self.staff_a, self.tenant_a)
        qs = user_ma.get_queryset(req_a)

        self.assertIn(self.staff_a, qs)
        self.assertNotIn(self.staff_b, qs)

    def test_foreignkey_dropdown_choices_are_scoped_to_tenant(self):
        proposal_ma = ProposalAdmin(Proposal, admin.site)
        req_a = self._build_request(self.staff_a, self.tenant_a)

        # Check client field choices
        client_field = Proposal._meta.get_field('client')
        field_form = proposal_ma.formfield_for_foreignkey(client_field, req_a)
        qs_clients = field_form.queryset

        self.assertIn(self.client_a, qs_clients)
        self.assertNotIn(self.client_b, qs_clients)

        # Check insurer field choices
        insurer_field = Proposal._meta.get_field('insurer')
        field_form = proposal_ma.formfield_for_foreignkey(insurer_field, req_a)
        qs_insurers = field_form.queryset

        self.assertIn(self.insurer_a, qs_insurers)
        self.assertNotIn(self.insurer_b, qs_insurers)

    def test_save_model_blocks_cross_tenant_manipulation(self):
        ma = ClientAdmin(Client, admin.site)
        req_a = self._build_request(self.staff_a, self.tenant_a)

        tampered_client = Client(
            tenant=self.tenant_b,  # Tenant B when user only has Tenant A
            name='Tentativa Cross-Tenant',
            person_type=PersonType.INDIVIDUAL,
            tax_id='000.111.222-33',
        )

        with self.assertRaises(PermissionDenied):
            ma.save_model(req_a, tampered_client, form=None, change=False)

    def test_has_change_permission_denied_for_other_tenant(self):
        from django.contrib.auth.models import Permission
        from django.contrib.contenttypes.models import ContentType

        ct = ContentType.objects.get_for_model(Client)
        p = Permission.objects.get(content_type=ct, codename='change_client')
        self.staff_a.user_permissions.add(p)

        ma = ClientAdmin(Client, admin.site)
        req_a = self._build_request(self.staff_a, self.tenant_a)

        self.assertTrue(ma.has_change_permission(req_a, self.client_a))
        self.assertFalse(ma.has_change_permission(req_a, self.client_b))



class CustomHttpErrorViewsTestCase(TestCase):
    '''
    Verifies custom 403, 404, and 500 error handlers and template rendering.
    '''

    def setUp(self):
        self.factory = RequestFactory()

    def test_403_view_renders_correctly(self):
        req = self.factory.get('/forbidden/')
        resp = permission_denied_view(req)
        self.assertEqual(resp.status_code, 403)
        self.assertContains(resp, 'Acesso Negado', status_code=403)
        self.assertContains(resp, 'Erro 403', status_code=403)

    def test_404_view_renders_correctly(self):
        req = self.factory.get('/not-found/')
        resp = page_not_found_view(req)
        self.assertEqual(resp.status_code, 404)
        self.assertContains(resp, 'Página Não Encontrada', status_code=404)
        self.assertContains(resp, 'Erro 404', status_code=404)

    def test_500_view_renders_correctly(self):
        req = self.factory.get('/server-error/')
        resp = server_error_view(req)
        self.assertEqual(resp.status_code, 500)
        self.assertContains(resp, 'Instabilidade Temporária', status_code=500)
        self.assertContains(resp, 'Erro 500', status_code=500)


@override_settings(CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}})
class BaseTemplatePolishTestCase(TestCase):
    '''
    Verifies UI accessibility landmarks, mobile drawer menu, and alert dismiss in base template.
    '''


    def setUp(self):
        self.user = User.objects.create_user(
            email='user.polish@corretora.com.br',
            password='Password123!',
            first_name='Lucas',
            last_name='Corretor',
        )
        self.tenant = Tenant.objects.create(
            name='Corretora Viva Seguros',
            tax_id='73.238.406/0001-92',
            slug='viva-seguros',
        )
        TenantMembership.objects.create(
            user=self.user,
            tenant=self.tenant,
            role=TenantMembershipRole.ADMIN,
        )

    def test_accessible_landmarks_and_mobile_menu(self):
        self.client.force_login(self.user)
        resp = self.client.get(reverse('tenants:dashboard'))
        self.assertEqual(resp.status_code, 200)

        # Check skip link
        self.assertContains(resp, 'href="#main-content"')
        self.assertContains(resp, 'Pular para o conteúdo principal')

        # Check accessibility landmarks
        self.assertContains(resp, 'role="banner"')
        self.assertContains(resp, 'id="main-content"')
        self.assertContains(resp, 'role="main"')
        self.assertContains(resp, 'role="contentinfo"')

        # Check mobile menu toggle and drawer
        self.assertContains(resp, 'id="mobile-menu-toggle"')
        self.assertContains(resp, 'aria-expanded="false"')
        self.assertContains(resp, 'id="mobile-menu"')
        self.assertContains(resp, 'role="navigation"')
