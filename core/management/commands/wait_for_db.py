'''
Management command to pause execution until the database is available.
Mandatory for startup sequences and container orchestration (PRD Sections 25 and 31).
'''

import time
from django.core.management.base import BaseCommand
from django.db import connections
from django.db.utils import OperationalError


class Command(BaseCommand):
    '''
    Django command to wait for the database to become accessible.
    '''
    help = 'Aguardar até que o banco de dados PostgreSQL esteja pronto para conexões.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--timeout',
            type=int,
            default=30,
            help='Tempo limite máximo em segundos para aguardar o banco de dados (padrão: 30s).'
        )
        parser.add_argument(
            '--interval',
            type=float,
            default=1.0,
            help='Intervalo em segundos entre tentativas de conexão (padrão: 1s).'
        )

    def handle(self, *args, **options):
        timeout = options['timeout']
        interval = options['interval']
        start_time = time.time()

        self.stdout.write('Aguardando disponibilidade do banco de dados PostgreSQL...')

        db_conn = connections['default']
        connected = False

        while not connected:
            if time.time() - start_time > timeout:
                self.stderr.write(self.style.ERROR(
                    f'Tempo limite de {timeout}s excedido aguardando o banco de dados.'
                ))
                raise TimeoutError(f'Banco de dados indisponível após {timeout}s.')

            try:
                db_conn.ensure_connection()
                connected = True
            except OperationalError:
                self.stdout.write('Banco indisponível no momento, aguardando 1 segundo...')
                time.sleep(interval)

        self.stdout.write(self.style.SUCCESS('Banco de dados PostgreSQL disponível e conectado com sucesso!'))
