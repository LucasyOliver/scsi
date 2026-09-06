'''
Service layer for file and media attachment management.
Mediates access control, uploads, downloads, and lifecycle operations.
Follows PRD Sections 19.22, 38.1-38.7, ADR-007, ADR-014, and docs/permissions_matrix.md.
'''

import logging
import mimetypes
import os
from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied, SuspiciousOperation, ValidationError
from django.http import FileResponse, Http404
from django.utils.translation import gettext_lazy as _

from files.models import Attachment
from files.validators import (
    DEFAULT_MAX_FILE_SIZE,
    MIME_TYPE_MAPPING,
    compute_sha256,
    extract_and_validate_extension,
    generate_secure_storage_name,
    sanitize_filename,
    validate_file_magic_bytes,
    validate_file_size,
    validate_path_traversal,
)
from tenants.models import TenantMembership, TenantMembershipRole

logger = logging.getLogger(__name__)


class FileService:
    '''
    Centralized file service providing secure, authorized attachment handling.
    '''

    SUPPORTED_MODELS = {
        'client': ('clients', 'client'),
        'proposal': ('insurance', 'proposal'),
        'policy': ('insurance', 'policy'),
        'claim': ('claims', 'claim'),
    }

    @classmethod
    def get_user_membership(cls, user, tenant) -> TenantMembership | None:
        '''Fetches the active membership of a user in the given tenant.'''
        if not user or not user.is_authenticated or not tenant:
            return None
        return user.tenant_memberships.filter(
            tenant=tenant,
            is_active=True,
            tenant__is_active=True
        ).first()

    @classmethod
    def get_supported_content_types(cls) -> list[ContentType]:
        '''Returns list of ContentType instances permitted for attachments.'''
        cts = []
        for app_label, model in cls.SUPPORTED_MODELS.values():
            try:
                ct = ContentType.objects.get(app_label=app_label, model=model)
                cts.append(ct)
            except ContentType.DoesNotExist:
                continue
        return cts

    @classmethod
    def resolve_target_object(cls, content_type_str: str, object_id: str, tenant=None):
        '''
        Resolves the target domain object given a model name and object id,
        ensuring tenant scoping and model allowlist.
        '''
        ct_clean = content_type_str.lower().strip()
        if ct_clean not in cls.SUPPORTED_MODELS:
            raise ValidationError(_(f'O modelo "{content_type_str}" não suporta anexos.'))

        app_label, model_name = cls.SUPPORTED_MODELS[ct_clean]
        try:
            content_type = ContentType.objects.get(app_label=app_label, model=model_name)
            model_class = content_type.model_class()
            query = model_class.objects.filter(pk=object_id)
            if tenant:
                query = query.filter(tenant=tenant)
            target = query.first()
            if not target:
                raise Http404(_('Objeto de destino não encontrado no tenant atual.'))
            return target, content_type
        except ContentType.DoesNotExist:
            raise Http404(_('Tipo de conteúdo não configurado.'))

    @classmethod
    def is_object_assigned_to_user(cls, user, target_object) -> bool:
        '''
        Checks whether target domain object is assigned to or owned by the given user.
        '''
        if not user or not user.is_authenticated or not target_object:
            return False

        # Direct user fields
        for attr in ('user_id', 'assigned_user_id', 'created_by_id'):
            if hasattr(target_object, attr) and getattr(target_object, attr) == user.id:
                return True

        # Policy / Claim relations
        if hasattr(target_object, 'policy'):
            policy = target_object.policy
            for attr in ('user_id', 'assigned_user_id', 'created_by_id'):
                if hasattr(policy, attr) and getattr(policy, attr) == user.id:
                    return True
            if hasattr(policy, 'commissions'):
                if policy.commissions.filter(producer__user=user).exists():
                    return True
                if policy.commissions.filter(agent__user=user).exists():
                    return True

        # Client: check CRM negotiations or commissions
        if target_object.__class__.__name__ == 'Client':
            try:
                from crm.models import Negotiation
                if Negotiation.objects.filter(client=target_object, producer=user).exists():
                    return True
            except Exception:
                pass
            try:
                from commissions.models import Commission
                if Commission.objects.filter(policy__client=target_object, producer__user=user).exists():
                    return True
                if Commission.objects.filter(policy__client=target_object, agent__user=user).exists():
                    return True
            except Exception:
                pass

        return False

    @classmethod
    def can_upload_attachment(cls, user, target_object) -> bool:
        '''
        Validates whether user has upload permission on the target object (Matrix 3.6).
        OWNER, MANAGER, ADMIN, OPERATIONAL: True within tenant.
        AGENT, PRODUCER: True (Próprio) only if assigned to target.
        '''
        if not user or not user.is_authenticated:
            return False

        if user.is_superuser:
            return True

        tenant = getattr(target_object, 'tenant', None)
        if not tenant:
            return False

        membership = cls.get_user_membership(user, tenant)
        if not membership:
            return False

        role = membership.role
        if role in {
            TenantMembershipRole.OWNER,
            TenantMembershipRole.MANAGER,
            TenantMembershipRole.ADMIN,
            TenantMembershipRole.OPERATIONAL,
        }:
            return True

        if role in {TenantMembershipRole.AGENT, TenantMembershipRole.PRODUCER}:
            return cls.is_object_assigned_to_user(user, target_object)

        return False

    @classmethod
    def can_download_attachment(cls, user, attachment: Attachment) -> bool:
        '''
        Validates whether user has download permission on attachment (Matrix 3.6 & PRD 38.5).
        OWNER, MANAGER, ADMIN, OPERATIONAL: Total (within tenant).
        AGENT, PRODUCER: Próprio (uploaded by user or assigned to user).
        '''
        if not user or not user.is_authenticated:
            return False

        if user.is_superuser:
            return True

        tenant = attachment.tenant
        membership = cls.get_user_membership(user, tenant)
        if not membership:
            return False

        role = membership.role
        if role in {
            TenantMembershipRole.OWNER,
            TenantMembershipRole.MANAGER,
            TenantMembershipRole.ADMIN,
            TenantMembershipRole.OPERATIONAL,
        }:
            return True

        if role in {TenantMembershipRole.AGENT, TenantMembershipRole.PRODUCER}:
            # Sim (Próprio): If user was the uploader
            if attachment.uploaded_by_id == user.id:
                return True
            # Or if user is assigned to the target object
            return cls.is_object_assigned_to_user(user, attachment.content_object)

        return False

    @classmethod
    def can_delete_attachment(cls, user, attachment: Attachment) -> bool:
        '''
        Validates whether user can delete an attachment (Matrix 3.6).
        OWNER, MANAGER, ADMIN: True.
        AGENT, PRODUCER, OPERATIONAL: False (Negado).
        '''
        if not user or not user.is_authenticated:
            return False

        if user.is_superuser:
            return True

        tenant = attachment.tenant
        membership = cls.get_user_membership(user, tenant)
        if not membership:
            return False

        role = membership.role
        return role in {
            TenantMembershipRole.OWNER,
            TenantMembershipRole.MANAGER,
            TenantMembershipRole.ADMIN,
        }

    @classmethod
    def upload_attachment(
        cls,
        tenant,
        user,
        target_object,
        uploaded_file,
        description: str = ''
    ) -> Attachment:
        '''
        Uploads, validates, hashes, and stores an attachment securely.
        '''
        if not cls.can_upload_attachment(user, target_object):
            raise PermissionDenied(_('Você não possui permissão para anexar arquivos neste registro.'))

        # 1. Size Validation
        validate_file_size(uploaded_file)

        # 2. Extension Extraction and Allowlist Validation
        original_filename = sanitize_filename(uploaded_file.name)
        extension = extract_and_validate_extension(original_filename)

        # 3. Magic Bytes / Header Validation
        validate_file_magic_bytes(uploaded_file, extension)

        # 4. Checksum Calculation
        checksum = compute_sha256(uploaded_file)

        # 5. Determine MIME Type
        mime_type = MIME_TYPE_MAPPING.get(extension)
        if not mime_type:
            mime_type, _encoding = mimetypes.guess_type(original_filename)
        if not mime_type:
            mime_type = 'application/octet-stream'

        # 6. Generate Secure Storage Name (PRD 38.3)
        storage_name = generate_secure_storage_name(extension)

        # 7. Resolve ContentType
        content_type = ContentType.objects.get_for_model(target_object)

        # 8. Create Attachment Model
        attachment = Attachment(
            tenant=tenant,
            content_type=content_type,
            object_id=str(target_object.pk),
            original_name=original_filename,
            storage_name=storage_name,
            mime_type=mime_type,
            size_bytes=uploaded_file.size,
            checksum=checksum,
            description=description.strip(),
            uploaded_by=user,
        )

        # 9. Save file through Django FileField with safe path
        attachment.file.save(storage_name, uploaded_file, save=False)
        attachment.save()

        # 10. Path Traversal Validation post-save
        validate_path_traversal(attachment.file.path, str(settings.MEDIA_ROOT))

        logger.info(
            'Anexo criado com sucesso: id=%s, tenant=%s, arquivo=%s, checksum=%s',
            attachment.id, tenant.pk, attachment.original_name, attachment.checksum
        )

        return attachment

    @classmethod
    def get_download_file_response(cls, user, attachment: Attachment, inline: bool = False) -> FileResponse:
        '''
        Builds an authorized FileResponse streaming the file securely.
        Enforces tenant check, permissions, and path traversal security.
        '''
        if not cls.can_download_attachment(user, attachment):
            raise PermissionDenied(_('Acesso não autorizado a este arquivo.'))

        # Validate storage path strictly
        try:
            file_path = attachment.file.path
            validate_path_traversal(file_path, str(settings.MEDIA_ROOT))
            if not os.path.exists(file_path):
                logger.error('Arquivo físico não encontrado no storage: %s', file_path)
                raise Http404(_('O arquivo físico não foi encontrado no servidor.'))
        except (AttributeError, ValueError, SuspiciousOperation) as exc:
            logger.warning('Violação de path traversal ou caminho inválido: %s', exc)
            raise SuspiciousOperation(_('Caminho de arquivo inválido.'))

        # Open file binary stream
        file_handle = open(file_path, 'rb')
        response = FileResponse(file_handle, content_type=attachment.mime_type)

        # Safe Content-Disposition and security headers (PRD 38.5, 38.6)
        disposition_type = 'inline' if (inline and attachment.is_previewable) else 'attachment'
        safe_filename = attachment.original_name.replace('"', '\\"')
        response['Content-Disposition'] = f'{disposition_type}; filename="{safe_filename}"'
        response['X-Content-Type-Options'] = 'nosniff'
        response['Cache-Control'] = 'private, no-cache, no-store, must-revalidate'

        return response

    @classmethod
    def delete_attachment(cls, user, attachment: Attachment) -> None:
        '''
        Deletes attachment and its underlying physical storage file with authorization checks.
        '''
        if not cls.can_delete_attachment(user, attachment):
            raise PermissionDenied(_('Apenas administradores e gerentes podem excluir anexos.'))

        logger.info(
            'Excluindo anexo id=%s, nome=%s, tenant=%s por usuário=%s',
            attachment.id, attachment.original_name, attachment.tenant_id, user.id
        )
        attachment.delete()
