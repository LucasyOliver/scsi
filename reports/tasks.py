'''
Asynchronous Celery tasks for heavy report and export generation.
Follows PRD Section 34.3 and Sprint 9 checklist.
'''

import logging
from celery import shared_task
from reports.models import ReportJob
from reports.services import ReportService

logger = logging.getLogger(__name__)


@shared_task(bind=True, name='reports.tasks.generate_report_job_task')
def generate_report_job_task(self, report_job_id: str):
    '''
    Executes a ReportJob asynchronously in a Celery worker.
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
