'''
Asynchronous Celery tasks for heavy report and export generation.
Follows PRD Section 24.2, 24.3, 34.3 and Sprint 11 checklist.
'''

import logging
from celery import shared_task
from django.utils import timezone
from core.celery_base import SCSIBaseTask
from reports.models import ReportJob, ReportJobStatus
from reports.services import ReportService

logger = logging.getLogger(__name__)


@shared_task(
    bind=True,
    base=SCSIBaseTask,
    name='reports.tasks.generate_report_job_task',
    autoretry_for=(Exception,),
    retry_backoff=True,
    max_retries=3,
)
def generate_report_job_task(self, report_job_id: str):
    '''
    Executes a ReportJob asynchronously in a Celery worker with automated retries and timeout protection.
    '''
    logger.info('Iniciando Celery task para ReportJob %s (task_id=%s)', report_job_id, self.request.id)
    try:
        job = ReportJob.objects.get(pk=report_job_id)
    except ReportJob.DoesNotExist:
        logger.error('ReportJob %s não encontrado para processamento assíncrono.', report_job_id)
        return {'status': 'error', 'message': 'ReportJob not found'}

    job.task_id = self.request.id or ''
    job.save(update_fields=['task_id'])

    processed_job = ReportService.execute_report_job(job)
    return {
        'status': processed_job.status,
        'report_job_id': str(processed_job.pk),
        'row_count': processed_job.row_count,
    }


@shared_task(
    bind=True,
    base=SCSIBaseTask,
    name='reports.tasks.cleanup_expired_reports_task',
    autoretry_for=(Exception,),
    retry_backoff=True,
    max_retries=3,
)
def cleanup_expired_reports_task(self, days_retention: int = 30):
    '''
    Periodic task to clean up old report artifacts and database jobs (PRD Section 24.2).
    '''
    cutoff = timezone.now() - timezone.timedelta(days=days_retention)
    logger.info('Executando limpeza periódica de relatórios anteriores a %s (%d dias)...', cutoff, days_retention)

    old_jobs = ReportJob.objects.filter(
        created_at__lt=cutoff,
        status__in=[ReportJobStatus.COMPLETED, ReportJobStatus.FAILED]
    )

    count = 0
    for job in old_jobs:
        if job.file:
            try:
                job.file.delete(save=False)
            except Exception as e:
                logger.warning('Erro ao remover arquivo de relatório %s: %s', job.id, e)
        job.delete()
        count += 1

    logger.info('Limpeza de relatórios concluída: %d jobs removidos.', count)
    return {'status': 'success', 'cleaned_count': count}
