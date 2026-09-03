'''
Custom runserver command that serves static files and allows the web server
to start even if the database is temporarily down or unreachable, complying
with Section 30 and AC-06 of PRD.
'''

from django.contrib.staticfiles.management.commands.runserver import Command as StaticfilesRunserverCommand
from django.db.utils import OperationalError


class Command(StaticfilesRunserverCommand):
    '''
    Gracefully handle database absence during runserver startup migration check.
    '''

    def check_migrations(self):
        try:
            super().check_migrations()
        except OperationalError:
            self.stdout.write(
                self.style.WARNING(
                    'Aviso: Banco de dados indisponivel no momento. '
                    'Servidor iniciado em modo leve (endpoint /health/ 200 OK sem banco).'
                )
            )
