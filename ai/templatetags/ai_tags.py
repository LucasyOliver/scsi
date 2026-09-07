'''
Custom template tags for the SCSI AI subsystem.
Provides render_ai_summary tag to embed the AI summary card across detail views.
Follows PRD RF-24.
'''

from django import template
from django.contrib.contenttypes.models import ContentType
from ai.models import AISummary

register = template.Library()


@register.inclusion_tag('ai/includes/summary_card.html', takes_context=True)
def render_ai_summary(context, entity):
    '''
    Renders the interactive AI summary card for any domain entity (Client, Policy, Proposal, Claim, Negotiation).
    Automatically fetches the latest summary scoped to the active tenant.
    '''
    request = context.get('request')
    tenant = getattr(request, 'tenant', None) if request else None

    if not entity or not tenant:
        return {
            'summary': None,
            'content_type': '',
            'object_id': 0,
            'request': request,
        }

    content_type = ContentType.objects.get_for_model(entity)
    latest_summary = AISummary.objects.filter(
        tenant=tenant,
        content_type=content_type,
        object_id=entity.pk,
    ).order_by('-created_at').first()

    return {
        'summary': latest_summary,
        'content_type': content_type.model,
        'object_id': entity.pk,
        'request': request,
        'csrf_token': context.get('csrf_token'),
    }


@register.filter(name='safe_markdown')
def safe_markdown_filter(value: str) -> str:
    '''
    Template filter to render Markdown as secure sanitized HTML.
    Prevents XSS while allowing rich formatting (tables, lists, bold, links).
    Fulfills PRD Section 11.1, 23.3, and RF-25.
    '''
    from django.utils.safestring import mark_safe
    from ai.streaming import render_safe_markdown
    return mark_safe(render_safe_markdown(value))
