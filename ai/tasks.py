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
    Asynchronous Celery task to generate AI summary for an object (PRD Section 24.2).
    Will be fully expanded in Sprint 13.
    '''
    from ai.models import AISummary, SummaryStatus
    try:
        summary = AISummary.objects.get(id=summary_id)
        summary.status = SummaryStatus.PROCESSING
        summary.save(update_fields=['status'])
        logger.info(f'Processing AI summary task {self.request.id} for summary ID {summary_id}')
        return {'status': 'processed', 'summary_id': summary_id}
    except AISummary.DoesNotExist:
        logger.warning(f'AISummary with ID {summary_id} not found.')
        return {'status': 'not_found', 'summary_id': summary_id}
    except Exception as exc:
        logger.error(f'Error processing AI summary ID {summary_id}: {exc}')
        raise self.retry(exc=exc)
