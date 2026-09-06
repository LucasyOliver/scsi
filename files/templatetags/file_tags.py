'''
Template tags and filters for file attachments and permissions.
'''

from django import template
from django.contrib.contenttypes.models import ContentType
from files.forms import AttachmentUploadForm
from files.models import Attachment
from files.services import FileService

register = template.Library()


@register.simple_tag
def get_object_attachments(target_object):
    '''
    Retrieves all attachments associated with a given domain object.
    '''
    if not target_object or not hasattr(target_object, 'pk'):
        return []

    try:
        content_type = ContentType.objects.get_for_model(target_object)
        return Attachment.objects.filter(
            content_type=content_type,
            object_id=str(target_object.pk),
            tenant=getattr(target_object, 'tenant', None)
        ).select_related('uploaded_by').order_by('-created_at')
    except Exception:
        return []


@register.simple_tag
def get_attachment_upload_form():
    '''
    Returns an instance of AttachmentUploadForm.
    '''
    return AttachmentUploadForm()


@register.simple_tag(takes_context=True)
def can_upload_files(context, target_object):
    '''
    Checks if current user can upload files to target_object.
    '''
    request = context.get('request')
    if not request or not hasattr(request, 'user'):
        return False
    return FileService.can_upload_attachment(request.user, target_object)


@register.simple_tag(takes_context=True)
def can_delete_file(context, attachment):
    '''
    Checks if current user can delete an attachment.
    '''
    request = context.get('request')
    if not request or not hasattr(request, 'user'):
        return False
    return FileService.can_delete_attachment(request.user, attachment)
