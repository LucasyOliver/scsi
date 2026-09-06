'''
Attachment model for SCSI protected media subsystem.
Follows PRD Section 19.22, Section 38, ADR-007 and ADR-014.
'''

import logging
import uuid
from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.urls import reverse
from base.models import TenantModel

logger = logging.getLogger(__name__)


def attachment_upload_path(instance, filename: str) -> str:
    '''
    Builds the multi-tenant directory path in media storage:
    tenants/<tenant_id>/<resource>/<secure_storage_name> (ADR-014).
    User-controlled filename is never used in the storage path (PRD 38.3).
    '''
    tenant_id = instance.tenant_id or 'shared'
    resource = 'general'
    if instance.content_type_id:
        resource = f'{instance.content_type.model}s'

    storage_name = instance.storage_name or f'{uuid.uuid4().hex}'
    return f'tenants/{tenant_id}/{resource}/{storage_name}'


class Attachment(TenantModel):
    '''
    Represents an authorized, tenant-scoped file attachment attached to a domain object
    (Client, Proposal, Policy, Claim) per PRD Section 19.22 and 38.1.
    '''

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
        verbose_name='Identificador Único (UUID)'
    )

    # Generic relation to domain entities (Client, Proposal, Policy, Claim)
    content_type = models.ForeignKey(
        ContentType,
        on_delete=models.CASCADE,
        verbose_name='Tipo do Objeto Vinculado'
    )
    object_id = models.CharField(
        max_length=64,
        db_index=True,
        verbose_name='ID do Objeto Vinculado'
    )
    content_object = GenericForeignKey('content_type', 'object_id')

    # Physical File storage reference
    file = models.FileField(
        upload_to=attachment_upload_path,
        max_length=500,
        verbose_name='Arquivo'
    )

    # Metadata
    original_name = models.CharField(
        max_length=255,
        verbose_name='Nome Original do Arquivo'
    )
    storage_name = models.CharField(
        max_length=255,
        verbose_name='Nome no Storage'
    )
    mime_type = models.CharField(
        max_length=100,
        verbose_name='Tipo MIME'
    )
    size_bytes = models.PositiveBigIntegerField(
        verbose_name='Tamanho em Bytes'
    )
    checksum = models.CharField(
        max_length=64,
        db_index=True,
        verbose_name='Checksum SHA-256'
    )
    description = models.CharField(
        max_length=255,
        blank=True,
        verbose_name='Descrição / Tipo de Documento'
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='uploaded_attachments',
        verbose_name='Enviado por'
    )

    class Meta:
        verbose_name = 'Anexo'
        verbose_name_plural = 'Anexos'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['tenant', 'content_type', 'object_id']),
            models.Index(fields=['tenant', 'created_at']),
            models.Index(fields=['checksum']),
        ]

    def __str__(self) -> str:
        return f'{self.original_name} ({self.size_display})'

    @property
    def size_display(self) -> str:
        '''Human-readable file size format.'''
        if self.size_bytes < 1024:
            return f'{self.size_bytes} B'
        elif self.size_bytes < 1024 * 1024:
            return f'{self.size_bytes / 1024:.1f} KB'
        else:
            return f'{self.size_bytes / (1024 * 1024):.1f} MB'

    @property
    def is_previewable(self) -> bool:
        '''Checks if the file can be previewed safely inline in modern browsers.'''
        return self.mime_type in {
            'application/pdf',
            'image/jpeg',
            'image/png',
            'image/webp',
        }

    @property
    def icon_name(self) -> str:
        '''Returns appropriate Iconify icon name based on MIME or extension.'''
        if self.mime_type == 'application/pdf':
            return 'solar:file-text-linear'
        elif self.mime_type.startswith('image/'):
            return 'solar:gallery-linear'
        elif 'sheet' in self.mime_type or 'excel' in self.mime_type or self.original_name.endswith(('.xls', '.xlsx', '.csv')):
            return 'solar:table-linear'
        elif 'word' in self.mime_type or self.original_name.endswith(('.doc', '.docx')):
            return 'solar:document-text-linear'
        return 'solar:file-linear'

    def get_download_url(self) -> str:
        '''Returns protected download URL.'''
        return reverse('files:attachment_download', kwargs={'pk': self.pk})

    def get_preview_url(self) -> str:
        '''Returns protected inline preview URL.'''
        return f"{reverse('files:attachment_download', kwargs={'pk': self.pk})}?inline=1"

    def get_delete_url(self) -> str:
        '''Returns protected deletion URL.'''
        return reverse('files:attachment_delete', kwargs={'pk': self.pk})

    def delete(self, *args, **kwargs):
        '''
        Safely deletes the physical file from disk when the model is deleted (PRD 38.7).
        '''
        if self.file:
            try:
                self.file.delete(save=False)
            except Exception as e:
                logger.warning('Falha ao excluir arquivo físico de anexo %s: %s', self.pk, e)
        super().delete(*args, **kwargs)
