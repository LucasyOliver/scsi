'''
Views for reports dashboard, generating exports, authorized downloads, and job management.
Follows PRD Sections 34.1-34.4, ADR-007, and ConcreteOS guidelines.
'''

import logging
import os
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied, SuspiciousOperation
from django.http import FileResponse, Http404, HttpResponseNotAllowed, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext_lazy as _
from django.views import View

from files.validators import validate_path_traversal
from reports.forms import ReportFilterForm
from reports.models import ReportFormat, ReportJob, ReportJobStatus, ReportType
from reports.services import ReportService
from reports.tasks import generate_report_job_task
from tenants.models import TenantMembership, TenantMembershipRole

logger = logging.getLogger(__name__)


class ReportBaseMixin:
    '''
    Mixin ensuring tenant validation and role-based permissions (Matrix 3.7).
    OPERATIONAL role is strictly prohibited from accessing reports.
    '''

    def get_user_membership(self, request):
        tenant = getattr(request, 'tenant', None)
        if not tenant:
            return None
        membership = getattr(request, 'tenant_membership', None)
        if not membership and request.user.is_authenticated:
            membership = TenantMembership.objects.filter(
                user=request.user, tenant=tenant, is_active=True
            ).first()
        return membership

    def check_report_permission(self, request):
        if request.user.is_superuser:
            return True

        membership = self.get_user_membership(request)
        if not membership:
            raise PermissionDenied(_('Acesso negado: vínculo ativo com a corretora não encontrado.'))

        # Matrix 3.7: OPERATIONAL is Negado for reports
        if membership.role == TenantMembershipRole.OPERATIONAL:
            raise PermissionDenied(_('Usuários do perfil Operacional não possuem permissão para emitir relatórios.'))

        return True


class ReportDashboardView(LoginRequiredMixin, ReportBaseMixin, View):
    '''
    Reports management hub. Displays configuration forms and recent export jobs.
    '''

    template_name = 'reports/report_dashboard.html'

    def get(self, request, *args, **kwargs):
        self.check_report_permission(request)
        tenant = getattr(request, 'tenant', None)
        if not tenant:
            messages.error(request, _('Corretora não selecionada.'))
            return redirect('tenants:dashboard')

        membership = self.get_user_membership(request)
        role = membership.role if membership else None

        # Build QuerySet for previous jobs
        jobs_qs = ReportJob.objects.filter(tenant=tenant).select_related('user').order_by('-created_at')
        if role in {TenantMembershipRole.AGENT, TenantMembershipRole.PRODUCER} and not request.user.is_superuser:
            # Restricted to own generated reports
            jobs_qs = jobs_qs.filter(user=request.user)

        form = ReportFilterForm(tenant=tenant)

        context = {
            'form': form,
            'recent_jobs': jobs_qs[:20],
            'total_jobs_count': jobs_qs.count(),
            'completed_jobs_count': jobs_qs.filter(status=ReportJobStatus.COMPLETED).count(),
            'pending_jobs_count': jobs_qs.filter(status__in=[ReportJobStatus.PENDING, ReportJobStatus.PROCESSING]).count(),
        }
        return render(request, self.template_name, context)


class ReportGenerateView(LoginRequiredMixin, ReportBaseMixin, View):
    '''
    Processes report trigger, creating ReportJob and delegating to Celery or executing synchronously.
    POST /reports/generate/
    '''

    def post(self, request, *args, **kwargs):
        self.check_report_permission(request)
        tenant = getattr(request, 'tenant', None)
        if not tenant:
            messages.error(request, _('Corretora não identificada.'))
            return redirect('tenants:dashboard')

        form = ReportFilterForm(request.POST, tenant=tenant)
        if not form.is_valid():
            for field, errs in form.errors.items():
                for err in errs:
                    messages.error(request, f'{err}')
            return redirect('reports:report_dashboard')

        report_type = form.cleaned_data['report_type']
        export_format = form.cleaned_data['export_format']
        run_async = form.cleaned_data.get('run_async', True)

        # Build filter dictionary
        filters = {}
        if form.cleaned_data.get('date_from'):
            filters['date_from'] = form.cleaned_data['date_from'].strftime('%Y-%m-%d')
        if form.cleaned_data.get('date_to'):
            filters['date_to'] = form.cleaned_data['date_to'].strftime('%Y-%m-%d')
        if form.cleaned_data.get('insurer'):
            filters['insurer_id'] = form.cleaned_data['insurer'].pk
        if form.cleaned_data.get('branch'):
            filters['branch_id'] = form.cleaned_data['branch'].pk
        if form.cleaned_data.get('status'):
            filters['status'] = form.cleaned_data['status'].strip()

        # Create ReportJob
        job = ReportJob.objects.create(
            tenant=tenant,
            user=request.user,
            report_type=report_type,
            export_format=export_format,
            filters=filters,
            status=ReportJobStatus.PENDING,
        )

        if run_async:
            try:
                task = generate_report_job_task.delay(str(job.pk))
                job.task_id = task.id
                job.save(update_fields=['task_id'])
                messages.success(
                    request,
                    _(f'Solicitação de relatório #{job.pk.hex[:8]} iniciada via Celery. Você receberá uma notificação quando estiver pronto.')
                )
            except Exception as e:
                logger.warning('Celery indisponível ou com erro (%s), chaveando para execução síncrona.', e)
                ReportService.execute_report_job(job)
                messages.success(
                    request,
                    _(f'Relatório #{job.pk.hex[:8]} gerado com sucesso.')
                )
        else:
            # Synchronous execution
            ReportService.execute_report_job(job)
            if job.status == ReportJobStatus.COMPLETED:
                messages.success(request, _('Relatório gerado com sucesso! Clique em Baixar para obter o arquivo.'))
            else:
                messages.error(request, _(f'Erro ao gerar relatório: {job.error_message}'))

        return redirect('reports:report_dashboard')


class ReportDownloadView(LoginRequiredMixin, ReportBaseMixin, View):
    '''
    Streams authorized generated report file (CSV or PDF).
    GET /reports/<uuid:pk>/download/
    '''

    def get(self, request, pk, *args, **kwargs):
        self.check_report_permission(request)
        tenant = getattr(request, 'tenant', None)
        if not tenant and not request.user.is_superuser:
            raise Http404(_('Corretora não identificada.'))

        job = ReportJob.objects.filter(pk=pk)
        if not request.user.is_superuser:
            job = job.filter(tenant=tenant)
        job = job.first()

        if not job:
            raise Http404(_('Relatório não encontrado.'))

        membership = self.get_user_membership(request)
        role = membership.role if membership else None
        if role in {TenantMembershipRole.AGENT, TenantMembershipRole.PRODUCER} and not request.user.is_superuser:
            if job.user_id != request.user.id:
                raise PermissionDenied(_('Você só pode baixar relatórios gerados por você.'))

        if job.status != ReportJobStatus.COMPLETED or not job.file:
            messages.warning(request, _('O relatório ainda está sendo processado ou falhou.'))
            return redirect('reports:report_dashboard')

        # Validate path traversal
        file_path = job.file.path
        try:
            validate_path_traversal(file_path, str(settings.MEDIA_ROOT))
            if not os.path.exists(file_path):
                raise Http404(_('Arquivo físico não encontrado.'))
        except SuspiciousOperation:
            raise SuspiciousOperation(_('Caminho inválido detectado.'))

        mime_type = 'text/csv' if job.export_format == ReportFormat.CSV else 'application/pdf'
        file_handle = open(file_path, 'rb')
        response = FileResponse(file_handle, content_type=mime_type)

        safe_filename = job.original_name or f'relatorio_{job.pk}.{job.export_format.lower()}'
        response['Content-Disposition'] = f'attachment; filename="{safe_filename}"'
        response['X-Content-Type-Options'] = 'nosniff'
        response['Cache-Control'] = 'private, no-cache, no-store, must-revalidate'

        return response


class ReportDeleteView(LoginRequiredMixin, ReportBaseMixin, View):
    '''
    Deletes a ReportJob and removes file from disk.
    POST /reports/<uuid:pk>/delete/
    '''

    def post(self, request, pk, *args, **kwargs):
        self.check_report_permission(request)
        tenant = getattr(request, 'tenant', None)
        job = ReportJob.objects.filter(pk=pk)
        if not request.user.is_superuser:
            job = job.filter(tenant=tenant)
        job = job.first()

        if not job:
            raise Http404(_('Relatório não encontrado.'))

        membership = self.get_user_membership(request)
        role = membership.role if membership else None
        if role in {TenantMembershipRole.AGENT, TenantMembershipRole.PRODUCER} and not request.user.is_superuser:
            if job.user_id != request.user.id:
                raise PermissionDenied(_('Você só pode excluir relatórios solicitados por você.'))

        job.delete()
        messages.success(request, _('Registro do relatório removido com sucesso.'))
        return redirect('reports:report_dashboard')

    def get(self, request, pk, *args, **kwargs):
        return HttpResponseNotAllowed(['POST'])


class ReportStatusView(LoginRequiredMixin, ReportBaseMixin, View):
    '''
    JSON status endpoint for polling async progress.
    GET /reports/<uuid:pk>/status/
    '''

    def get(self, request, pk, *args, **kwargs):
        self.check_report_permission(request)
        tenant = getattr(request, 'tenant', None)
        job = ReportJob.objects.filter(pk=pk)
        if not request.user.is_superuser:
            job = job.filter(tenant=tenant)
        job = job.first()

        if not job:
            return JsonResponse({'error': 'Not found'}, status=404)

        return JsonResponse({
            'id': str(job.pk),
            'status': job.status,
            'status_display': job.get_status_display(),
            'row_count': job.row_count,
            'file_size': job.file_size_display,
            'download_url': job.get_download_url() if job.status == ReportJobStatus.COMPLETED else None,
            'error_message': job.error_message if job.status == ReportJobStatus.FAILED else None,
        })
