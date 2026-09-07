'''
Celery configuration for SCSI project.
Configures Celery application, autodiscovery, and task integration.
Fulfills ADR-005, PRD Section 24, and Sprint 11 checklist.
'''

import os
from celery import Celery

# Set default Django settings module for 'celery' program.
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

app = Celery('scsi')

# Using a string here means the worker doesn't have to serialize
# the configuration object to child processes.
# - namespace='CELERY' means all celery-related configuration keys
#   should have a `CELERY_` prefix.
app.config_from_object('django.conf:settings', namespace='CELERY')

# Load task modules from all registered Django apps.
app.autodiscover_tasks()


@app.task(bind=True, ignore_result=True)
def debug_task(self):
    '''
    Debug task to test worker connectivity and logging.
    '''
    print(f'Request: {self.request!r}')
