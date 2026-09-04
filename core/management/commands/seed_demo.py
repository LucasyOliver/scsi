'''
Delegates to seed_base command.
Fulfills PRD Section 50 command line syntax: python manage.py seed_demo
'''

from django.core.management import call_command
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = 'Alias for seed_base command (PRD Section 50)'

    def handle(self, *args, **options):
        call_command('seed_base', *args, **options)
