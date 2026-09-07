'''
Package initialization for config.
Exposes the shared Celery application instance as celery_app.
'''

from .celery import app as celery_app

__all__ = ('celery_app',)
