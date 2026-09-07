"""
Unit and integration tests for Docker Swarm, Traefik, Wildcard TLS,
Overlay Networks, Secrets, Resource Limits, Start-First, Rollback,
and Deploy scripts (PRD Sections 26, 27, 28, 29, 31, 46 and Sprint 19).
"""

import os
from unittest.mock import MagicMock, patch
import yaml
from django.conf import settings
from django.core.management import call_command
from django.test import TestCase


class SwarmStackArchitectureTestCase(TestCase):
    """
    Tests for stack.yml topology, service definitions, networks, and secrets.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.stack_path = os.path.join(settings.BASE_DIR, "stack.yml")
        if not os.path.exists(cls.stack_path):
            raise FileNotFoundError(f"stack.yml não encontrado em {cls.stack_path}")

        with open(cls.stack_path, "r", encoding="utf-8") as f:
            cls.stack_data = yaml.safe_load(f)

        cls.services = cls.stack_data.get("services", {})
        cls.networks = cls.stack_data.get("networks", {})
        cls.secrets = cls.stack_data.get("secrets", {})

    def test_required_services_exist(self):
        """
        Verifies that all 7 required services exist in stack.yml.
        """
        required = ["app", "traefik", "db", "redis", "rabbitmq", "celery_worker", "celery_beat"]
        for svc in required:
            self.assertIn(svc, self.services, f"Serviço '{svc}' obrigatório ausente em stack.yml.")

    def test_overlay_networks_isolation_and_least_privilege(self):
        """
        Verifies network mappings and least privilege connectivity (PRD Section 26.2, 26.3, 27).
        """
        # Networks declared as external
        self.assertIn("traefik_public", self.networks)
        self.assertTrue(self.networks["traefik_public"].get("external"))
        self.assertIn("scsi_v1_internal", self.networks)
        self.assertTrue(self.networks["scsi_v1_internal"].get("external"))
        self.assertIn("scsi_v1_egress", self.networks)
        self.assertTrue(self.networks["scsi_v1_egress"].get("external"))

        # App: traefik_public and scsi_v1_internal (no egress)
        app_nets = self.services["app"].get("networks", [])
        self.assertIn("traefik_public", app_nets)
        self.assertIn("scsi_v1_internal", app_nets)
        self.assertNotIn("scsi_v1_egress", app_nets)

        # Worker & Beat: scsi_v1_internal and scsi_v1_egress (STRICTLY PROHIBITED in traefik_public)
        for svc in ["celery_worker", "celery_beat"]:
            nets = self.services[svc].get("networks", [])
            self.assertNotIn(
                "traefik_public",
                nets,
                f"CRÍTICO: '{svc}' NUNCA pode estar na rede traefik_public!"
            )
            self.assertIn("scsi_v1_internal", nets)
            self.assertIn("scsi_v1_egress", nets)

        # DB, Redis, RabbitMQ: only in scsi_v1_internal
        for svc in ["db", "redis", "rabbitmq"]:
            nets = self.services[svc].get("networks", [])
            self.assertIn("scsi_v1_internal", nets)
            self.assertNotIn("traefik_public", nets)
            self.assertNotIn("scsi_v1_egress", nets)

        # Traefik: only in traefik_public
        traefik_nets = self.services["traefik"].get("networks", [])
        self.assertIn("traefik_public", traefik_nets)
        self.assertNotIn("scsi_v1_internal", traefik_nets)

    def test_start_first_and_rollback_on_app(self):
        """
        Verifies zero-downtime rolling update strategy (start-first) and automatic rollback on failure (PRD Section 26.4).
        """
        app_deploy = self.services["app"].get("deploy", {})
        update_config = app_deploy.get("update_config", {})
        rollback_config = app_deploy.get("rollback_config", {})

        self.assertEqual(
            update_config.get("order"),
            "start-first",
            "O serviço app deve utilizar update_config.order: start-first para zero downtime."
        )
        self.assertEqual(
            update_config.get("failure_action"),
            "rollback",
            "O serviço app deve ter failure_action: rollback em caso de falha de atualização."
        )
        self.assertEqual(
            rollback_config.get("order"),
            "stop-first",
            "O rollback_config deve ser stop-first."
        )

    def test_resource_limits_and_reservations_on_all_services(self):
        """
        Verifies that resource limits and reservations are defined for all services to avoid resource exhaustion (PRD Section 26.4).
        """
        for name, svc in self.services.items():
            deploy = svc.get("deploy", {})
            resources = deploy.get("resources", {})
            limits = resources.get("limits", {})
            reservations = resources.get("reservations", {})

            self.assertIn("cpus", limits, f"Serviço '{name}' deve declarar limits.cpus")
            self.assertIn("memory", limits, f"Serviço '{name}' deve declarar limits.memory")
            self.assertIn("cpus", reservations, f"Serviço '{name}' deve declarar reservations.cpus")
            self.assertIn("memory", reservations, f"Serviço '{name}' deve declarar reservations.memory")

    def test_restart_policies_on_all_services(self):
        """
        Verifies restart_policy with condition: on-failure on all services (PRD Section 26.4).
        """
        for name, svc in self.services.items():
            deploy = svc.get("deploy", {})
            restart = deploy.get("restart_policy", {})
            self.assertEqual(
                restart.get("condition"),
                "on-failure",
                f"Serviço '{name}' deve ter restart_policy.condition: on-failure"
            )
            self.assertGreater(restart.get("max_attempts", 0), 0)

    def test_traefik_and_wildcard_tls_configuration(self):
        """
        Verifies Traefik configuration for DNS-01, Cloudflare provider, and wildcard labels (PRD Section 28).
        """
        traefik = self.services["traefik"]
        command = traefik.get("command", [])

        # Check DNS-01 and Cloudflare provider in Traefik command flags
        self.assertTrue(
            any("--certificatesresolvers.le-cloudflare.acme.dnschallenge=true" in arg for arg in command),
            "Traefik deve habilitar acme.dnschallenge."
        )
        self.assertTrue(
            any("--certificatesresolvers.le-cloudflare.acme.dnschallenge.provider=cloudflare" in arg for arg in command),
            "Traefik deve utilizar provider cloudflare."
        )
        self.assertTrue(
            any("trustedIPs" in arg for arg in command),
            "Traefik deve configurar trustedIPs do Cloudflare."
        )

        # Check token file secret
        env = traefik.get("environment", [])
        self.assertTrue(
            any("CF_DNS_API_TOKEN_FILE" in e for e in env),
            "Traefik deve apontar CF_DNS_API_TOKEN_FILE para o secret."
        )

        # Check labels on app
        app_labels = self.services["app"].get("deploy", {}).get("labels", [])
        self.assertTrue(any("traefik.enable=true" in l for l in app_labels))
        self.assertTrue(any("main=scsi.digital" in l for l in app_labels))
        self.assertTrue(any("sans=*.scsi.digital" in l for l in app_labels))
        self.assertTrue(any("certresolver=le-cloudflare" in l for l in app_labels))
        self.assertTrue(any("server.port=8000" in l for l in app_labels))

    def test_docker_secrets_definition(self):
        """
        Verifies that critical secrets are declared in stack.yml as external (PRD Section 29, 49).
        """
        required_secrets = [
            "CLOUDFLARE_DNS_API_TOKEN",
            "DJANGO_SECRET_KEY",
            "POSTGRES_PASSWORD",
            "RABBITMQ_DEFAULT_PASS",
            "OPENAI_API_KEY",
            "EMAIL_HOST_PASSWORD",
        ]
        for sec in required_secrets:
            self.assertIn(sec, self.secrets, f"Secret '{sec}' deve estar declarado em stack.yml.")
            self.assertTrue(self.secrets[sec].get("external"))


class MigrateWithLockCommandTestCase(TestCase):
    """
    Tests for migrate_with_lock management command (PRD Section 31, ADR-010).
    """

    def test_migrate_with_lock_non_postgres(self):
        """
        Verifies that migrate_with_lock executes successfully on non-Postgres databases (e.g. SQLite).
        """
        call_command("migrate_with_lock")

    @patch("core.management.commands.migrate_with_lock.Command._is_postgres", return_value=True)
    @patch("core.management.commands.migrate_with_lock.connections")
    @patch("core.management.commands.migrate_with_lock.call_command")
    def test_migrate_with_lock_postgres_mocked(self, mock_call_command, mock_connections, mock_is_pg):
        """
        Verifies advisory lock acquisition, migration execution, and lock release when running on PostgreSQL.
        """
        mock_cursor = MagicMock()
        # First call: pg_try_advisory_lock returns True (acquired)
        # Second call: pg_advisory_unlock returns True (released)
        mock_cursor.fetchone.side_effect = [(True,), (True,)]
        mock_conn = MagicMock()
        mock_conn.cursor.return_value.__enter__.return_value = mock_cursor
        mock_connections.__getitem__.return_value = mock_conn

        call_command("migrate_with_lock", collectstatic=False)

        # Assert advisory lock was acquired
        mock_cursor.execute.assert_any_call(
            "SELECT pg_try_advisory_lock(%s);",
            [742189]
        )
        # Assert call_command('migrate') was called
        mock_call_command.assert_called_with("migrate", interactive=False)
        # Assert advisory lock was released
        mock_cursor.execute.assert_any_call(
            "SELECT pg_advisory_unlock(%s);",
            [742189]
        )

    @patch("core.management.commands.migrate_with_lock.Command._is_postgres", return_value=True)
    @patch("core.management.commands.migrate_with_lock.connections")
    def test_migrate_with_lock_postgres_timeout(self, mock_connections, mock_is_pg):
        """
        Verifies TimeoutError is raised when advisory lock cannot be acquired within timeout.
        """
        mock_cursor = MagicMock()
        # Always returns False (locked by another instance)
        mock_cursor.fetchone.return_value = (False,)
        mock_conn = MagicMock()
        mock_conn.cursor.return_value.__enter__.return_value = mock_cursor
        mock_connections.__getitem__.return_value = mock_conn

        with self.assertRaises(TimeoutError):
            call_command("migrate_with_lock", timeout=1)


class OperationalScriptsTestCase(TestCase):
    """
    Tests for operational scripts in scripts/ (PRD Sections 29.3, 33, 46.30).
    """

    def test_deploy_script_exists_and_adheres_to_standards(self):
        deploy_script = os.path.join(settings.BASE_DIR, "scripts", "deploy.sh")
        self.assertTrue(os.path.exists(deploy_script), "scripts/deploy.sh deve existir.")
        self.assertTrue(os.access(deploy_script, os.X_OK), "scripts/deploy.sh deve ser executável.")

        with open(deploy_script, "r", encoding="utf-8") as f:
            content = f.read()

        # Strict error handling
        self.assertIn("set -euo pipefail", content)
        # Rule 29.3: source .env is strictly prohibited as command
        exec_lines = [l.strip() for l in content.splitlines() if not l.strip().startswith("#")]
        self.assertFalse(any(l.startswith("source .env") or l.startswith(". .env") for l in exec_lines))
        # References stack and stack.yml
        self.assertIn("stack.yml", content)
        self.assertIn("scsi_v1", content)
        self.assertIn("docker stack deploy", content)

    def test_create_networks_script_exists_and_is_executable(self):
        script = os.path.join(settings.BASE_DIR, "scripts", "create_networks.sh")
        self.assertTrue(os.path.exists(script), "scripts/create_networks.sh deve existir.")
        self.assertTrue(os.access(script, os.X_OK), "scripts/create_networks.sh deve ser executável.")

        with open(script, "r", encoding="utf-8") as f:
            content = f.read()

        self.assertIn("set -euo pipefail", content)
        self.assertIn("traefik_public", content)
        self.assertIn("scsi_v1_internal", content)
        self.assertIn("scsi_v1_egress", content)

    def test_create_secrets_script_exists_and_is_executable(self):
        script = os.path.join(settings.BASE_DIR, "scripts", "create_secrets.sh")
        self.assertTrue(os.path.exists(script), "scripts/create_secrets.sh deve existir.")
        self.assertTrue(os.access(script, os.X_OK), "scripts/create_secrets.sh deve ser executável.")

        with open(script, "r", encoding="utf-8") as f:
            content = f.read()

        self.assertIn("set -euo pipefail", content)
        exec_lines = [l.strip() for l in content.splitlines() if not l.strip().startswith("#")]
        self.assertFalse(any(l.startswith("source .env") or l.startswith(". .env") for l in exec_lines))
        self.assertIn("CLOUDFLARE_DNS_API_TOKEN", content)
        self.assertIn("DJANGO_SECRET_KEY", content)

    def test_backup_script_exists_and_is_executable(self):
        script = os.path.join(settings.BASE_DIR, "scripts", "backup.sh")
        self.assertTrue(os.path.exists(script), "scripts/backup.sh deve existir.")
        self.assertTrue(os.access(script, os.X_OK), "scripts/backup.sh deve ser executável.")

        with open(script, "r", encoding="utf-8") as f:
            content = f.read()

        self.assertIn("set -euo pipefail", content)
        exec_lines = [l.strip() for l in content.splitlines() if not l.strip().startswith("#")]
        self.assertFalse(any(l.startswith("source .env") or l.startswith(". .env") for l in exec_lines))
        self.assertIn("pg_dump", content)
        self.assertIn("media", content)
