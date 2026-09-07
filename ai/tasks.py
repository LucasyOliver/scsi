'''
Celery tasks for asynchronous AI operations (summaries, processing).
Follows PRD Sections 21.1, 24.2, and Sprint 13 roadmap.
'''

import logging
from celery import shared_task

logger = logging.getLogger(__name__)


@shared_task(
    bind=True,
    max_retries=3,
    default_retry_delay=60,
    name='ai.generate_ai_summary'
)
def generate_ai_summary(self, summary_id: int):
    '''
    Asynchronous Celery task to generate AI summary for an entity (PRD Section 24.2).
    Follows Sprint 13 specifications.
    '''
    from ai.services.summary_service import AISummaryService

    logger.info(f'Starting Celery task {self.request.id} for AISummary ID {summary_id}')
    try:
        summary = AISummaryService.process_summary(summary_id)
        return {
            'status': summary.status,
            'summary_id': summary_id,
            'generated_at': summary.generated_at.isoformat() if summary.generated_at else None,
        }
    except Exception as exc:
        logger.error(f'Error executing Celery task for AISummary ID {summary_id}: {exc}', exc_info=True)
        raise self.retry(exc=exc)
