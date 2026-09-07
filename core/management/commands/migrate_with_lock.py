"""
Management command to run migrations with a PostgreSQL advisory lock (PRD Section 31, ADR-010).
Ensures only one replica executes migrations when multiple web replicas start concurrently in Docker Swarm.
"""

import time
import hashlib
from django.core.management.base import BaseCommand
from django.core.management import call_command
from django.db import connections, connection
from django.db.utils import OperationalError


# Stable 64-bit integer hash for SCSI migrations lock
SCSI_MIGRATION_LOCK_ID = 742189


class Command(BaseCommand):
    help = "Executa migrações Django utilizando Advisory Lock no PostgreSQL para evitar concorrência no Swarm."

    def add_arguments(self, parser):
        parser.add_argument(
            "--collectstatic",
            action="store_true",
            help="Executa collectstatic --noinput após a conclusão das migrações.",
        )
        parser.add_argument(
            "--timeout",
            type=int,
            default=120,
            help="Tempo limite máximo em segundos para aguardar o lock de assessoria (padrão: 120s).",
        )

    def _is_postgres(self):
        return connection.vendor == "postgresql"

    def _acquire_postgres_lock(self, cursor, timeout):
        """
        Attempts to acquire the advisory lock. Blocks until acquired or timeout.
        """
        start_time = time.time()
        self.stdout.write(f"Aguardando Advisory Lock PostgreSQL (ID: {SCSI_MIGRATION_LOCK_ID})...")
        while True:
            cursor.execute("SELECT pg_try_advisory_lock(%s);", [SCSI_MIGRATION_LOCK_ID])
            locked = cursor.fetchone()[0]
            if locked:
                self.stdout.write(self.style.SUCCESS("  ✓ Advisory Lock PostgreSQL adquirido com sucesso."))
                return True
            if time.time() - start_time > timeout:
                raise TimeoutError(f"Tempo limite excedido ({timeout}s) aguardando Advisory Lock PostgreSQL.")
            time.sleep(1.0)

    def _release_postgres_lock(self, cursor):
        """
        Releases the acquired advisory lock.
        """
        try:
            cursor.execute("SELECT pg_advisory_unlock(%s);", [SCSI_MIGRATION_LOCK_ID])
            unlocked = cursor.fetchone()[0]
            if unlocked:
                self.stdout.write(self.style.SUCCESS("  ✓ Advisory Lock PostgreSQL liberado com sucesso."))
            else:
                self.stdout.write(self.style.WARNING("  ! Advisory Lock não estava retido pela sessão atual."))
        except Exception as exc:
            self.stderr.write(self.style.ERROR(f"Erro ao liberar Advisory Lock: {exc}"))

    def handle(self, *args, **options):
        timeout = options["timeout"]
        run_collectstatic = options["collectstatic"]

        # 1. Garantir que a conexão padrão com o banco está ativa
        conn = connections["default"]
        conn.ensure_connection()

        if self._is_postgres():
            with conn.cursor() as cursor:
                self._acquire_postgres_lock(cursor, timeout)
                try:
                    self.stdout.write("Executando migrações de banco de dados (migrate)...")
                    call_command("migrate", interactive=False)
                    self.stdout.write(self.style.SUCCESS("Migrações concluídas com sucesso."))
                finally:
                    self._release_postgres_lock(cursor)
        else:
            self.stdout.write("Banco de dados não-PostgreSQL detectado. Executando migrações diretamente...")
            call_command("migrate", interactive=False)
            self.stdout.write(self.style.SUCCESS("Migrações concluídas com sucesso."))

        # 2. Executar collectstatic se solicitado
        if run_collectstatic:
            self.stdout.write("Executando coleta de arquivos estáticos (collectstatic)...")
            call_command("collectstatic", interactive=False, clear=True)
            self.stdout.write(self.style.SUCCESS("Arquivos estáticos coletados com sucesso."))
