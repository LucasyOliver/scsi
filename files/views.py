'''
Views for file attachment management, protected uploads, and authorized downloads.
Follows PRD Sections 19.22, 38.5, 38.6, ADR-007, ADR-014, and ConcreteOS design tokens.
'''

import logging
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Q
from django.http import Http404, HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext_lazy as _
from django.views import View
from django.views.generic import ListView

from files.forms import AttachmentUploadForm
from files.models import Attachment
from files.services import FileService
from tenants.models import TenantMembership, TenantMembershipRole

logger = logging.getLogger(__name__)


class AttachmentListView(LoginRequiredMixin, ListView):
    '''
    Lists all attachments in the current tenant with role-based filtering,
    search by filename or description, and entity filtering.
    '''

    model = Attachment
    template_name = 'files/attachment_list.html'
    context_object_name = 'attachments'
    paginate_by = 20

    def get_queryset(self):
        tenant = getattr(self.request, 'tenant', None)
        if not tenant:
            return Attachment.objects.none()

        user = self.request.user
        membership = getattr(self.request, 'tenant_membership', None)
        if not membership and user.is_authenticated:
            membership = TenantMembership.objects.filter(
                user=user,
                tenant=tenant,
                is_active=True
            ).first()

        role = membership.role if membership else None

        # Base tenant-isolated queryset
        qs = Attachment.objects.filter(tenant=tenant).select_related(
            'content_type', 'uploaded_by'
        ).order_by('-created_at')

        # Role-based filtering for AGENT and PRODUCER (Sim - Próprio)
        if role in {TenantMembershipRole.AGENT, TenantMembershipRole.PRODUCER} and not user.is_superuser:
            permitted_ids = []
            for att in qs:
                if FileService.can_download_attachment(user, att):
                    permitted_ids.append(att.id)
            qs = qs.filter(id__in=permitted_ids)

        # Search query
        query = self.request.GET.get('q', '').strip()
        if query:
            qs = qs.filter(
                Q(original_name__icontains=query) |
                Q(description__icontains=query)
            )

        # Filter by entity type
        entity = self.request.GET.get('entity', '').strip().lower()
        if entity in FileService.SUPPORTED_MODELS:
            app_label, model_name = FileService.SUPPORTED_MODELS[entity]
            try:
                ct = ContentType.objects.get(app_label=app_label, model=model_name)
                qs = qs.filter(content_type=ct)
            except ContentType.DoesNotExist:
                pass

        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        total_count = self.get_queryset().count()
        context['total_attachments'] = total_count
        context['search_query'] = self.request.GET.get('q', '')
        context['selected_entity'] = self.request.GET.get('entity', '')
        context['supported_entities'] = [
            ('client', 'Clientes'),
            ('proposal', 'Propostas'),
            ('policy', 'Apólices'),
            ('claim', 'Sinistros'),
        ]
        return context


class AttachmentUploadView(LoginRequiredMixin, View):
    '''
    Handles protected upload of files attached to a specific domain object.
    POST /files/upload/
    '''

    def post(self, request, *args, **kwargs):
        tenant = getattr(request, 'tenant', None)
        if not tenant:
            messages.error(request, _('Nenhuma corretora ativa selecionada.'))
            return redirect('tenants:dashboard')

        content_type_str = request.POST.get('content_type', '').strip()
        object_id = request.POST.get('object_id', '').strip()
        next_url = request.POST.get('next', '').strip()

        if not content_type_str or not object_id:
            messages.error(request, _('Parâmetros de objeto inválidos para anexo.'))
            return redirect(next_url or 'files:attachment_list')

        form = AttachmentUploadForm(request.POST, request.FILES)
        if not form.is_valid():
            for field, errs in form.errors.items():
                for err in errs:
                    messages.error(request, f'{err}')
            return redirect(next_url or 'files:attachment_list')

        try:
            target_object, _ct = FileService.resolve_target_object(
                content_type_str, object_id, tenant=tenant
            )
        except Http404:
            messages.error(request, _('O registro de destino não foi localizado.'))
            return redirect(next_url or 'files:attachment_list')
        except ValidationError as e:
            messages.error(request, str(e))
            return redirect(next_url or 'files:attachment_list')

        uploaded_file = form.cleaned_data['file']
        description = form.cleaned_data.get('description', '')

        try:
            attachment = FileService.upload_attachment(
                tenant=tenant,
                user=request.user,
                target_object=target_object,
                uploaded_file=uploaded_file,
                description=description,
            )
            messages.success(
                request,
                _(f'Arquivo "{attachment.original_name}" anexado com sucesso!')
            )
        except PermissionDenied as e:
            messages.error(request, str(e))
        except ValidationError as e:
            messages.error(request, str(e))
        except Exception as e:
            logger.exception('Erro inesperado no upload de anexo: %s', e)
            messages.error(request, _('Ocorreu um erro ao processar o upload do arquivo.'))

        return redirect(next_url or 'files:attachment_list')


class AttachmentDownloadView(LoginRequiredMixin, View):
    '''
    Streams authorized file content to authenticated users.
    GET /files/<uuid:pk>/download/
    Direct static URL access is strictly forbidden (PRD 38.5, ADR-007).
    '''

    def get(self, request, pk, *args, **kwargs):
        tenant = getattr(request, 'tenant', None)
        if not tenant and not request.user.is_superuser:
            raise Http404(_('Corretora não identificada.'))

        # Enforce tenant scoping: return 404 for cross-tenant attachment access
        attachment = Attachment.objects.filter(pk=pk)
        if not request.user.is_superuser:
            attachment = attachment.filter(tenant=tenant)
        attachment = attachment.first()

        if not attachment:
            raise Http404(_('Arquivo não encontrado.'))

        inline = request.GET.get('inline', '0') == '1'
        try:
            return FileService.get_download_file_response(request.user, attachment, inline=inline)
        except PermissionDenied as e:
            raise PermissionDenied(str(e))


class AttachmentDeleteView(LoginRequiredMixin, View):
    '''
    Handles deletion of an attachment and its storage file.
    POST /files/<uuid:pk>/delete/
    Allowed only for OWNER, MANAGER, and ADMIN (Matrix 3.6).
    '''

    def post(self, request, pk, *args, **kwargs):
        tenant = getattr(request, 'tenant', None)
        attachment = Attachment.objects.filter(pk=pk)
        if not request.user.is_superuser:
            attachment = attachment.filter(tenant=tenant)
        attachment = attachment.first()

        if not attachment:
            raise Http404(_('Arquivo não encontrado.'))

        next_url = request.POST.get('next', request.META.get('HTTP_REFERER', ''))

        try:
            original_name = attachment.original_name
            FileService.delete_attachment(request.user, attachment)
            messages.success(request, _(f'Anexo "{original_name}" removido com sucesso.'))
        except PermissionDenied as e:
            messages.error(request, str(e))
        except Exception as e:
            logger.exception('Erro ao excluir anexo: %s', e)
            messages.error(request, _('Erro ao excluir anexo do servidor.'))

        return redirect(next_url or 'files:attachment_list')

    def get(self, request, pk, *args, **kwargs):
        return HttpResponseNotAllowed(['POST'])
