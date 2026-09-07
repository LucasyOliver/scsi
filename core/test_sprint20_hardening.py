"""
Comprehensive Hardening, Disaster Recovery, Tenant Isolation, File Authorization,
AI Tools Isolation, Logging, Healthchecks, HTTPS, and Resilience Tests.
Covers Sprint 20 requirements and acceptance criteria (PRD Section 52).
"""

import os
import uuid
from decimal import Decimal
from unittest.mock import patch, MagicMock
import yaml
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, Client as HttpClient, override_settings
from django.urls import reverse
from django.utils import timezone

from tenants.models import Tenant, TenantMembership, TenantMembershipRole, TenantPlan
from clients.models import Client, PersonType
from insurance.models import InsuranceBranch, Policy, PolicyStatus
from insurers.models import Insurer
from files.models import Attachment
from files.services import FileService
from ai.tools.client_tools import search_client_fn
from ai.tools.insurance_tools import search_policies_fn
from ai.tools.metric_tools import get_metrics_fn
from ai.tools.registry import get_agent_tools

User = get_user_model()


@override_settings(CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}})
class HardeningAndOperationalTestCase(TestCase):
    """
    Tests for Sprint 20: Tenant Isolation, File Authorization, AI Tools,
    Logging, Healthcheck, HTTPS, Restore Script, and Swarm Resilience.
    """

    @classmethod
    def setUpTestData(cls):
        # Tenant 1
        cls.tenant_1 = Tenant.objects.create(
            name="Corretora Alfa",
            legal_name="Corretora Alfa Seguros Ltda",
            tax_id="11111111000111",
            slug="corretora-alfa",
            plan=TenantPlan.PRO,
            is_active=True,
        )
        cls.user_1 = User.objects.create_user(
            email="corretor1@alfa.com.br",
            password="Password123!",
            first_name="Corretor",
            last_name="Alfa",
        )
        TenantMembership.objects.create(
            tenant=cls.tenant_1,
            user=cls.user_1,
            role=TenantMembershipRole.ADMIN,
            is_active=True,
        )
        cls.client_1 = Client.objects.create(
            tenant=cls.tenant_1,
            person_type=PersonType.INDIVIDUAL,
            name="Segurado Alfa 1",
            tax_id="11122233344",
            email="alfa1@email.com",
            is_active=True,
        )
        cls.insurer_1 = Insurer.objects.create(
            tenant=cls.tenant_1,
            name="Porto Seguro Alfa",
            tax_id="11222333000101",
        )
        cls.branch_1 = InsuranceBranch.objects.create(
            tenant=cls.tenant_1,
            name="Automóvel Alfa",
        )
        cls.policy_1 = Policy.objects.create(
            tenant=cls.tenant_1,
            client=cls.client_1,
            insurer=cls.insurer_1,
            branch=cls.branch_1,
            policy_number="ALFA-POL-001",
            status=PolicyStatus.ACTIVE,
            start_date=timezone.now().date(),
            end_date=timezone.now().date() + timezone.timedelta(days=365),
            premium_amount=Decimal("2500.00"),
            commission_amount=Decimal("250.00"),
        )
        test_file_content = b"%PDF-1.4 header and sample PDF content for Alfa"
        cls.uploaded_file_1 = SimpleUploadedFile("apolice_alfa.pdf", test_file_content, content_type="application/pdf")
        cls.protected_file_1 = FileService.upload_attachment(
            tenant=cls.tenant_1,
            user=cls.user_1,
            target_object=cls.policy_1,
            uploaded_file=cls.uploaded_file_1,
            description="Apolice Alfa PDF",
        )

        # Tenant 2 (Victim / Target for negative cross-tenant tests)
        cls.tenant_2 = Tenant.objects.create(
            name="Corretora Beta",
            legal_name="Corretora Beta Seguros Ltda",
            tax_id="22222222000122",
            slug="corretora-beta",
            plan=TenantPlan.FREE,
            is_active=True,
        )
        cls.user_2 = User.objects.create_user(
            email="corretor2@beta.com.br",
            password="Password123!",
            first_name="Corretor",
            last_name="Beta",
        )
        TenantMembership.objects.create(
            tenant=cls.tenant_2,
            user=cls.user_2,
            role=TenantMembershipRole.ADMIN,
            is_active=True,
        )
        cls.client_2 = Client.objects.create(
            tenant=cls.tenant_2,
            person_type=PersonType.INDIVIDUAL,
            name="Segurado Beta 2",
            tax_id="55566677788",
            email="beta2@email.com",
            is_active=True,
        )
        cls.policy_2 = Policy.objects.create(
            tenant=cls.tenant_2,
            client=cls.client_2,
            insurer=cls.insurer_1,
            branch=cls.branch_1,
            policy_number="BETA-POL-002",
            status=PolicyStatus.ACTIVE,
            start_date=timezone.now().date(),
            end_date=timezone.now().date() + timezone.timedelta(days=365),
            premium_amount=Decimal("4000.00"),
            commission_amount=Decimal("400.00"),
        )
        test_file_content_2 = b"%PDF-1.4 header and sample PDF content for Beta"
        cls.uploaded_file_2 = SimpleUploadedFile("apolice_beta.pdf", test_file_content_2, content_type="application/pdf")
        cls.protected_file_2 = FileService.upload_attachment(
            tenant=cls.tenant_2,
            user=cls.user_2,
            target_object=cls.policy_2,
            uploaded_file=cls.uploaded_file_2,
            description="Apolice Beta PDF",
        )

    # --------------------------------------------------------------------------
    # 1. Tenant Isolation Review (Sprint 20)
    # --------------------------------------------------------------------------
    def test_tenant_isolation_positive_scenario(self):
        """
        User of Tenant 1 can view its own client and policy.
        """
        self.client.force_login(self.user_1)
        resp = self.client.get(reverse("clients:client_detail", kwargs={"pk": self.client_1.pk}))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Segurado Alfa 1")

    def test_tenant_isolation_negative_cross_tenant_scenario(self):
        """
        User of Tenant 1 CANNOT view client or policy of Tenant 2 (returns 404).
        """
        self.client.force_login(self.user_1)
        # Attempt to access Tenant 2's client
        resp = self.client.get(reverse("clients:client_detail", kwargs={"pk": self.client_2.pk}))
        self.assertEqual(resp.status_code, 404)

        # Attempt to access Tenant 2's policy
        resp_pol = self.client.get(reverse("insurance:policy_detail", kwargs={"pk": self.policy_2.pk}))
        self.assertEqual(resp_pol.status_code, 404)

    def test_tenant_isolation_queryset_boundaries(self):
        """
        Direct queries filtered by tenant never leak records from other tenants.
        """
        clients_tenant_1 = Client.objects.filter(tenant=self.tenant_1)
        self.assertIn(self.client_1, clients_tenant_1)
        self.assertNotIn(self.client_2, clients_tenant_1)

        policies_tenant_1 = Policy.objects.filter(tenant=self.tenant_1)
        self.assertIn(self.policy_1, policies_tenant_1)
        self.assertNotIn(self.policy_2, policies_tenant_1)

    # --------------------------------------------------------------------------
    # 2. File Authorization Review (ADR-007, ADR-014, Sprint 20)
    # --------------------------------------------------------------------------
    def test_file_authorization_positive(self):
        """
        Authorized user of Tenant 1 can download its own protected file.
        """
        self.client.force_login(self.user_1)
        url = reverse("files:attachment_download", kwargs={"pk": self.protected_file_1.pk})
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["Content-Type"], "application/pdf")
        self.assertIn("apolice_alfa.pdf", resp["Content-Disposition"])

    def test_file_authorization_negative_cross_tenant(self):
        """
        User of Tenant 1 attempting to download Tenant 2's file receives 404.
        """
        self.client.force_login(self.user_1)
        url = reverse("files:attachment_download", kwargs={"pk": self.protected_file_2.pk})
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 404)

    def test_file_authorization_unauthenticated(self):
        """
        Unauthenticated user cannot access protected files (redirects to login).
        """
        self.client.logout()
        url = reverse("files:attachment_download", kwargs={"pk": self.protected_file_1.pk})
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 302)

    # --------------------------------------------------------------------------
    # 3. AI Tools Isolation and Read-Only Review (ADR-006, Sprint 20)
    # --------------------------------------------------------------------------
    def test_ai_tools_tenant_isolation(self):
        """
        AI tools are bound to tenant context and return only records belonging to that tenant.
        """
        # Searching for client from Tenant 2 using Tenant 1's context must yield 0 results
        res_cross = search_client_fn(self.tenant_1, self.user_1, "trace-1", query="Beta")
        self.assertEqual(res_cross["status"], "success")
        self.assertEqual(res_cross["data"]["total_found"], 0)

        # Searching for client from Tenant 1 using Tenant 1's context finds the client
        res_own = search_client_fn(self.tenant_1, self.user_1, "trace-2", query="Alfa")
        self.assertEqual(res_own["status"], "success")
        self.assertEqual(res_own["data"]["total_found"], 1)
        self.assertEqual(res_own["data"]["clients"][0]["name"], "Segurado Alfa 1")

        # Policies isolation
        pol_cross = search_policies_fn(self.tenant_1, self.user_1, "trace-3", query="BETA-POL-002")
        self.assertEqual(pol_cross["status"], "success")
        self.assertEqual(pol_cross["data"]["total_found"], 0)

        # LangChain StructuredTools factory validation
        tools = get_agent_tools(self.tenant_1, self.user_1, "trace-4")
        self.assertGreaterEqual(len(tools), 9)
        tool_names = [t.name for t in tools]
        self.assertIn("search_client", tool_names)
        self.assertIn("search_policies", tool_names)
        self.assertIn("get_metrics", tool_names)

    def test_ai_tools_read_only_nature(self):
        """
        AI tools are strictly deterministic and read-only. Calling get_metrics does not alter DB.
        """
        client_count_before = Client.objects.count()
        policy_count_before = Policy.objects.count()

        metrics_res = get_metrics_fn(self.tenant_1, self.user_1, "trace-5", metric_group="all")
        self.assertEqual(metrics_res["status"], "success")
        self.assertIn("client_stats", metrics_res["data"])

        self.assertEqual(Client.objects.count(), client_count_before)
        self.assertEqual(Policy.objects.count(), policy_count_before)

    # --------------------------------------------------------------------------
    # 4. Logging Configuration Review (Sprint 20)
    # --------------------------------------------------------------------------
    def test_logging_configuration_structure(self):
        """
        Verifies structured logging configuration in settings (PRD Section 41, 42, 44, 47).
        """
        self.assertTrue(hasattr(settings, "LOGGING"))
        logging_conf = settings.LOGGING
        self.assertEqual(logging_conf.get("version"), 1)
        self.assertIn("console", logging_conf.get("handlers", {}))
        self.assertIn("verbose", logging_conf.get("formatters", {}))

        loggers = logging_conf.get("loggers", {})
        self.assertIn("django", loggers)
        self.assertIn("django.security", loggers)
        self.assertIn("django.request", loggers)
        self.assertIn("ai", loggers)
        self.assertIn("core", loggers)

    # --------------------------------------------------------------------------
    # 5. Healthcheck Endpoint Validation (PRD Section 30, Sprint 20)
    # --------------------------------------------------------------------------
    def test_healthcheck_endpoint(self):
        """
        Verifies GET /health/ is public, fast, returns HTTP 200 and JSON status healthy.
        """
        client = HttpClient()
        resp = client.get(reverse("health_check"))
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data.get("status"), "healthy")
        self.assertEqual(data.get("service"), "scsi-web")

    # --------------------------------------------------------------------------
    # 6. HTTPS and Security Settings Validation (PRD Section 42, 46.25)
    # --------------------------------------------------------------------------
    def test_https_and_proxy_security_settings(self):
        """
        Verifies SSL reverse proxy headers, trusted origins, and security headers.
        """
        self.assertEqual(settings.SECURE_PROXY_SSL_HEADER, ("HTTP_X_FORWARDED_PROTO", "https"))
        self.assertTrue(settings.USE_X_FORWARDED_HOST)
        self.assertTrue(settings.USE_X_FORWARDED_PORT)

        self.assertIn("https://scsi.digital", settings.CSRF_TRUSTED_ORIGINS)
        self.assertIn("https://*.scsi.digital", settings.CSRF_TRUSTED_ORIGINS)
        self.assertEqual(settings.X_FRAME_OPTIONS, "DENY")
        self.assertTrue(settings.SECURE_BROWSER_XSS_FILTER)
        self.assertTrue(settings.SECURE_CONTENT_TYPE_NOSNIFF)

    # --------------------------------------------------------------------------
    # 7. Operational Restore Script Validation (Sprint 20, scripts/restore.sh)
    # --------------------------------------------------------------------------
    def test_restore_script_exists_and_adheres_to_standards(self):
        """
        Verifies scripts/restore.sh existence, executable bit, and standards.
        """
        script_path = os.path.join(settings.BASE_DIR, "scripts", "restore.sh")
        self.assertTrue(os.path.exists(script_path), "scripts/restore.sh deve existir.")
        self.assertTrue(os.access(script_path, os.X_OK), "scripts/restore.sh deve ser executável.")

        with open(script_path, "r", encoding="utf-8") as f:
            content = f.read()

        self.assertIn("set -euo pipefail", content)
        exec_lines = [l.strip() for l in content.splitlines() if not l.strip().startswith("#")]
        self.assertFalse(any(l.startswith("source .env") or l.startswith(". .env") for l in exec_lines))
        self.assertIn("pg_restore", content)
        self.assertIn("scsi_v1_db", content)
        self.assertIn("scsi_v1_media_data", content)

    # --------------------------------------------------------------------------
    # 8. Capacity, Limits, Restart, Start-First & Rollback Review in stack.yml
    # --------------------------------------------------------------------------
    def test_stack_capacity_resilience_and_dns01_review(self):
        """
        Verifies that stack.yml satisfies all capacity, limits, start-first, rollback,
        and DNS-01 requirements (PRD Sections 26, 28, 46.26-46.29).
        """
        stack_path = os.path.join(settings.BASE_DIR, "stack.yml")
        self.assertTrue(os.path.exists(stack_path))

        with open(stack_path, "r", encoding="utf-8") as f:
            stack = yaml.safe_load(f)

        services = stack.get("services", {})

        # 1. Start-first on app
        app = services["app"]
        self.assertEqual(app["deploy"]["update_config"]["order"], "start-first")
        self.assertEqual(app["deploy"]["update_config"]["failure_action"], "rollback")
        self.assertEqual(app["deploy"]["rollback_config"]["order"], "stop-first")

        # 2. Restart policy on-failure for all services
        for svc_name, svc in services.items():
            self.assertEqual(
                svc["deploy"]["restart_policy"]["condition"],
                "on-failure",
                f"Serviço {svc_name} deve possuir restart_policy.condition: on-failure",
            )
            # 3. Resource limits and reservations
            limits = svc["deploy"]["resources"]["limits"]
            reservations = svc["deploy"]["resources"]["reservations"]
            self.assertIn("cpus", limits)
            self.assertIn("memory", limits)
            self.assertIn("cpus", reservations)
            self.assertIn("memory", reservations)

        # 4. Traefik DNS-01 and Wildcard TLS
        traefik = services["traefik"]
        self.assertTrue(
            any("--certificatesresolvers.le-cloudflare.acme.dnschallenge=true" in arg for arg in traefik["command"])
        )
        self.assertTrue(
            any("--certificatesresolvers.le-cloudflare.acme.dnschallenge.provider=cloudflare" in arg for arg in traefik["command"])
        )
        self.assertTrue(
            any("CF_DNS_API_TOKEN_FILE" in env for env in traefik["environment"])
        )
