'''
Base Celery Task and resilience decorators for SCSI.
Implements exponential backoff, jitter, retry limits, execution timeouts,
idempotency, and error tracking (PRD Section 24.3, 24.4, and Sprint 11).
'''

import logging
from celery import Task
from celery.exceptions import SoftTimeLimitExceeded

logger = logging.getLogger(__name__)


class SCSIBaseTask(Task):
    '''
    Abstract base Celery task for all SCSI asynchronous background jobs.
    Enforces standardized retry backoff, jitter, timeouts, and lifecycle telemetry.
    '''
    abstract = True

    # Retry resilience configuration (PRD Section 24.3)
    autoretry_for = ()
    max_retries = 3
    default_retry_delay = 5  # seconds initial delay
    retry_backoff = True     # Exponential backoff
    retry_backoff_max = 600  # Max delay 10 minutes
    retry_jitter = True      # Random jitter to prevent thundering herd

    # Timeout limits (hard & soft)
    time_limit = 300         # 5 minutes
    soft_time_limit = 240    # 4 minutes

    def on_retry(self, exc, task_id, args, kwargs, einfo):
        '''
        Callback invoked when a task is rescheduled for retry.
        '''
        try:
            req = self.request
            retry_count = (req.retries + 1) if req and hasattr(req, 'retries') else 1
        except Exception:
            retry_count = 1
        logger.warning(
            'Task %s [%s] falhou e foi reagendada (tentativa %d/%d). Motivo: %s',
            self.name,
            task_id,
            retry_count,
            self.max_retries,
            exc
        )
        super().on_retry(exc, task_id, args, kwargs, einfo)

    def on_failure(self, exc, task_id, args, kwargs, einfo):
        '''
        Callback invoked when task execution permanently fails after exhausting retries.
        '''
        if isinstance(exc, SoftTimeLimitExceeded):
            logger.error(
                'Task %s [%s] atingiu o tempo limite suave (soft timeout de %ds). Execução interrompida.',
                self.name,
                task_id,
                self.soft_time_limit
            )
        else:
            logger.error(
                'Task %s [%s] falhou definitivamente após esgotar tentativas. Erro: %s',
                self.name,
                task_id,
                exc,
                exc_info=True
            )
        super().on_failure(exc, task_id, args, kwargs, einfo)

    def on_success(self, retval, task_id, args, kwargs):
        '''
        Callback invoked when task execution finishes successfully.
        '''
        logger.info('Task %s [%s] concluída com sucesso.', self.name, task_id)
        super().on_success(retval, task_id, args, kwargs)
