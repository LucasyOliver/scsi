'''
Management command to wait for core infrastructure services:
PostgreSQL, RabbitMQ Broker, and Redis Result Backend/Cache (PRD Section 24, 25, 30 and Sprint 11).
'''

import time
from django.core.management.base import BaseCommand
from django.db import connections
from django.db.utils import OperationalError
from django.conf import settings
import django_redis
from kombu.exceptions import OperationalError as KombuOperationalError
from config.celery import app as celery_app


class Command(BaseCommand):
    '''
    Waits for infrastructure dependencies (Database, Redis, RabbitMQ) to be available.
    '''
    help = 'Aguardar até que banco de dados, broker RabbitMQ e cache/backend Redis estejam disponíveis.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--timeout',
            type=int,
            default=30,
            help='Tempo limite máximo em segundos para aguardar os serviços (padrão: 30s).'
        )
        parser.add_argument(
            '--interval',
            type=float,
            default=1.0,
            help='Intervalo em segundos entre tentativas de conexão (padrão: 1s).'
        )
        parser.add_argument(
            '--service',
            type=str,
            default='all',
            choices=['all', 'db', 'redis', 'broker'],
            help='Serviço específico para aguardar: all, db, redis, broker (padrão: all).'
        )

    def _wait_for_db(self, timeout, interval):
        self.stdout.write('Aguardando banco de dados PostgreSQL...')
        start_time = time.time()
        conn = connections['default']
        while True:
            if time.time() - start_time > timeout:
                raise TimeoutError(f'Banco de dados indisponível após {timeout}s.')
            try:
                conn.ensure_connection()
                self.stdout.write(self.style.SUCCESS('  ✓ PostgreSQL conectado com sucesso.'))
                break
            except OperationalError:
                time.sleep(interval)

    def _wait_for_redis(self, timeout, interval):
        self.stdout.write('Aguardando Redis (Cache / Result Backend)...')
        start_time = time.time()
        while True:
            if time.time() - start_time > timeout:
                raise TimeoutError(f'Redis indisponível após {timeout}s.')
            try:
                client = django_redis.get_redis_connection()
                client.ping()
                self.stdout.write(self.style.SUCCESS('  ✓ Redis conectado com sucesso.'))
                break
            except Exception:
                time.sleep(interval)

    def _wait_for_broker(self, timeout, interval):
        self.stdout.write('Aguardando RabbitMQ Broker...')
        start_time = time.time()
        while True:
            if time.time() - start_time > timeout:
                raise TimeoutError(f'RabbitMQ broker indisponível após {timeout}s.')
            try:
                with celery_app.connection_for_read() as conn:
                    conn.connect()
                self.stdout.write(self.style.SUCCESS('  ✓ RabbitMQ broker conectado com sucesso.'))
                break
            except (KombuOperationalError, Exception):
                time.sleep(interval)

    def handle(self, *args, **options):
        timeout = options['timeout']
        interval = options['interval']
        target_service = options['service']

        self.stdout.write(f'Verificando prontidão dos serviços de infraestrutura (timeout: {timeout}s)...')

        try:
            if target_service in ['all', 'db']:
                self._wait_for_db(timeout, interval)
            if target_service in ['all', 'redis']:
                self._wait_for_redis(timeout, interval)
            if target_service in ['all', 'broker']:
                self._wait_for_broker(timeout, interval)
        except TimeoutError as exc:
            self.stderr.write(self.style.ERROR(str(exc)))
            raise exc

        self.stdout.write(self.style.SUCCESS('Todos os serviços solicitados estão prontos para operação!'))
