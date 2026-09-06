'''
Service layer for report data extraction, CSV generation, and ReportLab PDF rendering.
Follows PRD Sections 34.1, 34.2, 34.3, ADR-007, and ConcreteOS guidelines.
'''

import csv
import io
import logging
import uuid
from decimal import Decimal
from django.conf import settings
from django.core.files.base import ContentFile
from django.db.models import Sum
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from accounts.models import CustomUser
from claims.models import Claim
from clients.models import Client
from commissions.models import Commission, CommissionSettlement
from insurance.models import Policy, Proposal, Renewal
from notifications.services import NotificationService
from notifications.models import NotificationType
from reports.models import ReportFormat, ReportJob, ReportJobStatus, ReportType
from tenants.models import TenantMembership, TenantMembershipRole

# ReportLab imports
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import (
    HRFlowable,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from reportlab.pdfgen import canvas

logger = logging.getLogger(__name__)


class NumberedCanvas(canvas.Canvas):
    '''
    Two-pass canvas for dynamic total page counting in ReportLab.
    '''

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self.draw_page_number(num_pages)
            super().showPage()
        super().save()

    def draw_page_number(self, page_count):
        self.saveState()
        self.setFont('Helvetica', 8)
        self.setFillColor(colors.HexColor('#6B7280'))
        
        # Footer line
        page_width, page_height = self._pagesize
        self.setStrokeColor(colors.HexColor('#E5E7EB'))
        self.setLineWidth(0.5)
        self.line(30, 30, page_width - 30, 30)

        # Footer text
        footer_text = 'SCSI — Sistema de Gestão para Corretora de Seguros Inteligente | Documento Confidencial'
        self.drawString(30, 20, footer_text)
        page_str = f'Página {self._pageNumber} de {page_count}'
        self.drawRightString(page_width - 30, 20, page_str)
        self.restoreState()


class ReportService:
    '''
    Central domain service for reporting, filtering, and document rendering.
    '''

    @classmethod
    def get_user_role(cls, user, tenant) -> str | None:
        '''Resolves user role within tenant.'''
        if not user or not tenant:
            return None
        membership = TenantMembership.objects.filter(
            user=user, tenant=tenant, is_active=True
        ).first()
        return membership.role if membership else None

    @classmethod
    def build_queryset(cls, tenant, user, report_type: str, filters: dict):
        '''
        Constructs and filters the domain QuerySet enforcing strict tenant isolation
        and role-based portfolio scoping (Matrix 3.7).
        '''
        role = cls.get_user_role(user, tenant)
        is_restricted = role in {TenantMembershipRole.AGENT, TenantMembershipRole.PRODUCER} and not user.is_superuser

        date_from = filters.get('date_from')
        date_to = filters.get('date_to')
        insurer_id = filters.get('insurer_id')
        branch_id = filters.get('branch_id')
        status = filters.get('status')

        if report_type == ReportType.POLICIES:
            qs = Policy.objects.filter(tenant=tenant).select_related(
                'client', 'insurer', 'branch'
            )
            if is_restricted:
                qs = qs.filter(commissions__producer__user=user) | qs.filter(commissions__agent__user=user)
            if date_from:
                qs = qs.filter(start_date__gte=date_from)
            if date_to:
                qs = qs.filter(start_date__lte=date_to)
            if insurer_id:
                qs = qs.filter(insurer_id=insurer_id)
            if branch_id:
                qs = qs.filter(branch_id=branch_id)
            if status:
                qs = qs.filter(status=status)
            return qs.distinct().order_by('-start_date')

        elif report_type == ReportType.PROPOSALS:
            qs = Proposal.objects.filter(tenant=tenant).select_related(
                'client', 'insurer', 'branch'
            )
            if is_restricted:
                qs = qs.filter(client__negotiations__producer=user)
            if date_from:
                qs = qs.filter(issued_at__gte=date_from)
            if date_to:
                qs = qs.filter(issued_at__lte=date_to)
            if insurer_id:
                qs = qs.filter(insurer_id=insurer_id)
            if branch_id:
                qs = qs.filter(branch_id=branch_id)
            if status:
                qs = qs.filter(status=status)
            return qs.distinct().order_by('-issued_at')

        elif report_type == ReportType.CLAIMS:
            qs = Claim.objects.filter(tenant=tenant).select_related(
                'policy__client', 'policy__insurer', 'covered_item'
            )
            if is_restricted:
                qs = qs.filter(policy__commissions__producer__user=user) | qs.filter(policy__commissions__agent__user=user)
            if date_from:
                qs = qs.filter(event_date__gte=date_from)
            if date_to:
                qs = qs.filter(event_date__lte=date_to)
            if status:
                qs = qs.filter(status=status)
            return qs.distinct().order_by('-event_date')

        elif report_type == ReportType.COMMISSIONS:
            qs = Commission.objects.filter(tenant=tenant).select_related(
                'policy__client', 'policy__insurer', 'producer', 'agent'
            )
            if is_restricted:
                qs = qs.filter(producer__user=user) | qs.filter(agent__user=user)
            if date_from:
                qs = qs.filter(created_at__date__gte=date_from)
            if date_to:
                qs = qs.filter(created_at__date__lte=date_to)
            if status:
                qs = qs.filter(status=status)
            return qs.distinct().order_by('-created_at')

        elif report_type == ReportType.CLIENTS:
            qs = Client.objects.filter(tenant=tenant)
            if is_restricted:
                qs = qs.filter(negotiations__producer=user)
            person_type = filters.get('person_type')
            if person_type:
                qs = qs.filter(person_type=person_type)
            is_active = filters.get('is_active')
            if is_active in ('true', True, 'True'):
                qs = qs.filter(is_active=True)
            elif is_active in ('false', False, 'False'):
                qs = qs.filter(is_active=False)
            return qs.distinct().order_by('name')

        elif report_type == ReportType.RENEWALS:
            qs = Renewal.objects.filter(tenant=tenant).select_related(
                'policy__client', 'policy__insurer', 'owner_user'
            )
            if is_restricted:
                qs = qs.filter(owner_user=user)
            if date_from:
                qs = qs.filter(target_date__gte=date_from)
            if date_to:
                qs = qs.filter(target_date__lte=date_to)
            if status:
                qs = qs.filter(status=status)
            return qs.distinct().order_by('target_date')

        return Policy.objects.none()

    @classmethod
    def generate_csv(cls, queryset, report_type: str) -> tuple[bytes, int]:
        '''
        Renders QuerySet to CSV with Brazilian Excel UTF-8 BOM encoding and semicolon delimiter.
        '''
        output = io.StringIO()
        writer = csv.writer(output, delimiter=';', quoting=csv.QUOTE_MINIMAL)

        row_count = 0

        if report_type == ReportType.POLICIES:
            writer.writerow([
                'Número da Apólice', 'Cliente / Segurado', 'CPF / CNPJ',
                'Seguradora', 'Ramo', 'Início Vigência', 'Fim Vigência',
                'Prêmio Total (R$)', 'Comissão (R$)', 'Status'
            ])
            for p in queryset:
                writer.writerow([
                    p.policy_number,
                    p.client.name,
                    p.client.tax_id,
                    p.insurer.name,
                    p.branch.name,
                    p.start_date.strftime('%d/%m/%Y'),
                    p.end_date.strftime('%d/%m/%Y'),
                    f'{p.premium_amount:.2f}'.replace('.', ','),
                    f'{p.commission_amount:.2f}'.replace('.', ','),
                    p.get_status_display(),
                ])
                row_count += 1

        elif report_type == ReportType.PROPOSALS:
            writer.writerow([
                'Número da Proposta', 'Cliente / Segurado', 'Seguradora',
                'Ramo', 'Data de Emissão', 'Validade', 'Prêmio Total (R$)',
                'Importância Segurada (R$)', 'Status'
            ])
            for prop in queryset:
                writer.writerow([
                    prop.number,
                    prop.client.name,
                    prop.insurer.name,
                    prop.branch.name,
                    prop.issued_at.strftime('%d/%m/%Y'),
                    prop.valid_until.strftime('%d/%m/%Y') if prop.valid_until else '—',
                    f'{prop.premium_amount:.2f}'.replace('.', ','),
                    f'{prop.insured_amount:.2f}'.replace('.', ','),
                    prop.get_status_display(),
                ])
                row_count += 1

        elif report_type == ReportType.CLAIMS:
            writer.writerow([
                'Número do Sinistro', 'Apólice', 'Cliente', 'Data do Evento',
                'Data do Aviso', 'Valor Estimado / Indenizado (R$)', 'Franquia Paga (R$)', 'Status'
            ])
            for c in queryset:
                writer.writerow([
                    c.claim_number,
                    c.policy.policy_number,
                    c.policy.client.name,
                    c.event_date.strftime('%d/%m/%Y'),
                    c.reported_at.strftime('%d/%m/%Y %H:%M'),
                    f'{c.amount:.2f}'.replace('.', ','),
                    f'{c.deductible_paid:.2f}'.replace('.', ','),
                    c.get_status_display(),
                ])
                row_count += 1

        elif report_type == ReportType.COMMISSIONS:
            writer.writerow([
                'Apólice', 'Seguradora', 'Produtor', 'Agente Parceiro',
                'Base de Cálculo', 'Valor da Comissão (R$)', 'Percentual (%)', 'Status'
            ])
            for comm in queryset:
                writer.writerow([
                    comm.policy.policy_number,
                    comm.policy.insurer.name,
                    comm.producer.name if comm.producer else '—',
                    comm.agent.name if comm.agent else '—',
                    comm.get_base_type_display(),
                    f'{comm.amount:.2f}'.replace('.', ','),
                    f'{comm.percentage:.2f}'.replace('.', ','),
                    comm.get_status_display(),
                ])
                row_count += 1

        elif report_type == ReportType.CLIENTS:
            writer.writerow([
                'Nome Completo / Razão Social', 'Tipo Pessoa', 'CPF / CNPJ',
                'E-mail', 'Telefone', 'Cidade', 'UF', 'Status'
            ])
            for cli in queryset:
                writer.writerow([
                    cli.name,
                    cli.get_person_type_display(),
                    cli.tax_id,
                    cli.email,
                    cli.phone,
                    cli.address_city,
                    cli.address_state,
                    'Ativo' if cli.is_active else 'Inativo',
                ])
                row_count += 1

        elif report_type == ReportType.RENEWALS:
            writer.writerow([
                'Apólice Anterior', 'Segurado', 'Data Alvo de Renovação',
                'Responsável', 'Status', 'Nova Apólice Gerada'
            ])
            for r in queryset:
                writer.writerow([
                    r.policy.policy_number,
                    r.policy.client.name,
                    r.target_date.strftime('%d/%m/%Y'),
                    r.owner_user.get_short_name() if r.owner_user else '—',
                    r.get_status_display(),
                    r.renewed_policy.policy_number if r.renewed_policy else '—',
                ])
                row_count += 1

        csv_content = output.getvalue()
        # Prepend UTF-8 BOM
        csv_bytes = '\ufeff'.encode('utf-8') + csv_content.encode('utf-8')
        return csv_bytes, row_count

    @classmethod
    def generate_pdf(
        cls,
        tenant,
        user,
        queryset,
        report_type: str,
        filters: dict
    ) -> tuple[bytes, int]:
        '''
        Generates a styled, multi-page PDF document using ReportLab.
        Adheres to ConcreteOS design tokens and typographical hierarchy.
        '''
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=landscape(A4),
            leftMargin=30,
            rightMargin=30,
            topMargin=30,
            bottomMargin=40,
        )

        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            'ReportTitle',
            parent=styles['Heading1'],
            fontName='Helvetica-Bold',
            fontSize=16,
            leading=20,
            textColor=colors.HexColor('#0E0E0E'),
        )
        subtitle_style = ParagraphStyle(
            'ReportSubtitle',
            parent=styles['Normal'],
            fontName='Helvetica',
            fontSize=9,
            leading=12,
            textColor=colors.HexColor('#6B7280'),
        )
        header_cell_style = ParagraphStyle(
            'ReportHeaderCell',
            parent=styles['Normal'],
            fontName='Helvetica-Bold',
            fontSize=8,
            leading=10,
            textColor=colors.white,
        )
        body_cell_style = ParagraphStyle(
            'ReportBodyCell',
            parent=styles['Normal'],
            fontName='Helvetica',
            fontSize=7.5,
            leading=9,
            textColor=colors.HexColor('#0E0E0E'),
        )

        elements = []

        # 1. Header: Brokerage Branding & Title
        elements.append(Paragraph(f'{tenant.name} — SCSI Corretora Digital', subtitle_style))
        elements.append(Spacer(1, 2))

        report_title_display = dict(ReportType.choices).get(report_type, 'Relatório Gerencial')
        elements.append(Paragraph(report_title_display, title_style))
        
        gen_time = timezone.now().strftime('%d/%m/%Y às %H:%M')
        filter_parts = []
        if filters.get('date_from'):
            filter_parts.append(f"De: {filters['date_from']}")
        if filters.get('date_to'):
            filter_parts.append(f"Até: {filters['date_to']}")
        if filters.get('status'):
            filter_parts.append(f"Status: {filters['status']}")
        filter_str = (' | Filtros: ' + ', '.join(filter_parts)) if filter_parts else ''

        elements.append(Paragraph(f'Emitido em {gen_time} por {user.get_short_name()}{filter_str}', subtitle_style))
        elements.append(Spacer(1, 10))
        elements.append(HRFlowable(width='100%', thickness=1, color=colors.HexColor('#E5E7EB'), spaceBefore=2, spaceAfter=10))

        # 2. Build Table Headers and Rows
        headers = []
        rows = []
        col_widths = []

        if report_type == ReportType.POLICIES:
            headers = ['Apólice', 'Segurado', 'Seguradora', 'Ramo', 'Vigência Início', 'Vigência Fim', 'Prêmio (R$)', 'Comissão (R$)', 'Status']
            col_widths = [80, 150, 100, 90, 75, 75, 80, 80, 70]
            for p in queryset:
                rows.append([
                    Paragraph(p.policy_number, body_cell_style),
                    Paragraph(p.client.name, body_cell_style),
                    Paragraph(p.insurer.name, body_cell_style),
                    Paragraph(p.branch.name, body_cell_style),
                    Paragraph(p.start_date.strftime('%d/%m/%Y'), body_cell_style),
                    Paragraph(p.end_date.strftime('%d/%m/%Y'), body_cell_style),
                    Paragraph(f'R$ {p.premium_amount:,.2f}', body_cell_style),
                    Paragraph(f'R$ {p.commission_amount:,.2f}', body_cell_style),
                    Paragraph(p.get_status_display(), body_cell_style),
                ])

        elif report_type == ReportType.PROPOSALS:
            headers = ['Proposta', 'Segurado', 'Seguradora', 'Ramo', 'Emissão', 'Validade', 'Prêmio (R$)', 'Importância Seg. (R$)', 'Status']
            col_widths = [80, 150, 100, 90, 75, 75, 80, 90, 70]
            for prop in queryset:
                rows.append([
                    Paragraph(prop.number, body_cell_style),
                    Paragraph(prop.client.name, body_cell_style),
                    Paragraph(prop.insurer.name, body_cell_style),
                    Paragraph(prop.branch.name, body_cell_style),
                    Paragraph(prop.issued_at.strftime('%d/%m/%Y'), body_cell_style),
                    Paragraph(prop.valid_until.strftime('%d/%m/%Y') if prop.valid_until else '—', body_cell_style),
                    Paragraph(f'R$ {prop.premium_amount:,.2f}', body_cell_style),
                    Paragraph(f'R$ {prop.insured_amount:,.2f}', body_cell_style),
                    Paragraph(prop.get_status_display(), body_cell_style),
                ])

        elif report_type == ReportType.CLAIMS:
            headers = ['Sinistro', 'Apólice', 'Segurado', 'Data Evento', 'Data Aviso', 'Estimativa / Indenização', 'Franquia Paga', 'Status']
            col_widths = [85, 85, 170, 75, 90, 100, 95, 80]
            for c in queryset:
                rows.append([
                    Paragraph(c.claim_number, body_cell_style),
                    Paragraph(c.policy.policy_number, body_cell_style),
                    Paragraph(c.policy.client.name, body_cell_style),
                    Paragraph(c.event_date.strftime('%d/%m/%Y'), body_cell_style),
                    Paragraph(c.reported_at.strftime('%d/%m/%Y %H:%M'), body_cell_style),
                    Paragraph(f'R$ {c.amount:,.2f}', body_cell_style),
                    Paragraph(f'R$ {c.deductible_paid:,.2f}', body_cell_style),
                    Paragraph(c.get_status_display(), body_cell_style),
                ])

        elif report_type == ReportType.COMMISSIONS:
            headers = ['Apólice', 'Seguradora', 'Produtor', 'Agente Parceiro', 'Base de Cálculo', 'Comissão (R$)', 'Percentual', 'Status']
            col_widths = [90, 110, 130, 130, 110, 90, 60, 60]
            for comm in queryset:
                rows.append([
                    Paragraph(comm.policy.policy_number, body_cell_style),
                    Paragraph(comm.policy.insurer.name, body_cell_style),
                    Paragraph(comm.producer.name if comm.producer else '—', body_cell_style),
                    Paragraph(comm.agent.name if comm.agent else '—', body_cell_style),
                    Paragraph(comm.get_base_type_display(), body_cell_style),
                    Paragraph(f'R$ {comm.amount:,.2f}', body_cell_style),
                    Paragraph(f'{comm.percentage:.1f}%', body_cell_style),
                    Paragraph(comm.get_status_display(), body_cell_style),
                ])

        elif report_type == ReportType.CLIENTS:
            headers = ['Nome do Segurado / Razão Social', 'Tipo', 'CPF / CNPJ', 'E-mail', 'Telefone', 'Cidade / UF', 'Status']
            col_widths = [200, 50, 100, 150, 100, 110, 70]
            for cli in queryset:
                rows.append([
                    Paragraph(cli.name, body_cell_style),
                    Paragraph(cli.get_person_type_display(), body_cell_style),
                    Paragraph(cli.tax_id or '—', body_cell_style),
                    Paragraph(cli.email or '—', body_cell_style),
                    Paragraph(cli.phone or '—', body_cell_style),
                    Paragraph(f'{cli.address_city} - {cli.address_state}' if cli.address_city else '—', body_cell_style),
                    Paragraph('Ativo' if cli.is_active else 'Inativo', body_cell_style),
                ])

        elif report_type == ReportType.RENEWALS:
            headers = ['Apólice Original', 'Segurado', 'Data Alvo', 'Responsável', 'Nova Apólice Gerada', 'Status']
            col_widths = [110, 200, 100, 140, 120, 110]
            for r in queryset:
                rows.append([
                    Paragraph(r.policy.policy_number, body_cell_style),
                    Paragraph(r.policy.client.name, body_cell_style),
                    Paragraph(r.target_date.strftime('%d/%m/%Y'), body_cell_style),
                    Paragraph(r.owner_user.get_short_name() if r.owner_user else '—', body_cell_style),
                    Paragraph(r.renewed_policy.policy_number if r.renewed_policy else '—', body_cell_style),
                    Paragraph(r.get_status_display(), body_cell_style),
                ])

        # Prepare Table Data
        table_data = [[Paragraph(h, header_cell_style) for h in headers]]
        table_data.extend(rows)

        if not rows:
            table_data.append([Paragraph('Nenhum registro localizado para os filtros informados.', body_cell_style)] * len(headers))

        t = Table(table_data, colWidths=col_widths, repeatRows=1)
        t.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0E0E0E')),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING', (0, 0), (-1, -1), 4),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
            ('LEFTPADDING', (0, 0), (-1, -1), 4),
            ('RIGHTPADDING', (0, 0), (-1, -1), 4),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.HexColor('#FFFFFF'), colors.HexColor('#FBFBFB')]),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#E5E7EB')),
        ]))
        elements.append(t)

        # 3. Summary Footer Box
        elements.append(Spacer(1, 14))
        summary_text = f'Total de registros listados: <b>{len(rows)}</b>'

        if report_type == ReportType.POLICIES:
            total_premium = queryset.aggregate(s=Sum('premium_amount'))['s'] or Decimal('0.00')
            total_comm = queryset.aggregate(s=Sum('commission_amount'))['s'] or Decimal('0.00')
            summary_text += f' &bull; Prêmio Total: <b>R$ {total_premium:,.2f}</b> &bull; Comissão Total: <b>R$ {total_comm:,.2f}</b>'
        elif report_type == ReportType.COMMISSIONS:
            total_comm = queryset.aggregate(s=Sum('amount'))['s'] or Decimal('0.00')
            summary_text += f' &bull; Valor Total das Comissões: <b>R$ {total_comm:,.2f}</b>'
        elif report_type == ReportType.CLAIMS:
            total_claims = queryset.aggregate(s=Sum('amount'))['s'] or Decimal('0.00')
            summary_text += f' &bull; Valor Total Estimado: <b>R$ {total_claims:,.2f}</b>'

        summary_para = Paragraph(summary_text, subtitle_style)
        elements.append(KeepTogether([
            HRFlowable(width='100%', thickness=0.5, color=colors.HexColor('#E5E7EB'), spaceBefore=2, spaceAfter=6),
            summary_para
        ]))

        # Build Document
        doc.build(elements, canvasmaker=NumberedCanvas)
        pdf_bytes = buffer.getvalue()
        buffer.close()

        return pdf_bytes, len(rows)

    @classmethod
    def execute_report_job(cls, report_job: ReportJob) -> ReportJob:
        '''
        Executes report generation (either via Celery worker or synchronously),
        saves output to protected storage, updates job status, and sends completion notification.
        '''
        report_job.status = ReportJobStatus.PROCESSING
        report_job.started_at = timezone.now()
        report_job.save(update_fields=['status', 'started_at'])

        try:
            qs = cls.build_queryset(
                tenant=report_job.tenant,
                user=report_job.user,
                report_type=report_job.report_type,
                filters=report_job.filters,
            )

            ext = 'csv' if report_job.export_format == ReportFormat.CSV else 'pdf'
            storage_name = f'{uuid.uuid4().hex}.{ext}'
            timestamp_str = timezone.now().strftime('%Y%m%d_%H%M')
            original_name = f'relatorio_{report_job.report_type.lower()}_{timestamp_str}.{ext}'

            if report_job.export_format == ReportFormat.CSV:
                file_bytes, row_count = cls.generate_csv(qs, report_job.report_type)
            else:
                file_bytes, row_count = cls.generate_pdf(
                    tenant=report_job.tenant,
                    user=report_job.user,
                    queryset=qs,
                    report_type=report_job.report_type,
                    filters=report_job.filters,
                )

            # Save file to Django FileField
            report_job.storage_name = storage_name
            report_job.original_name = original_name
            report_job.row_count = row_count
            report_job.file_size_bytes = len(file_bytes)
            report_job.file.save(storage_name, ContentFile(file_bytes), save=False)
            report_job.status = ReportJobStatus.COMPLETED
            report_job.completed_at = timezone.now()
            report_job.save()

            # Create completion notification (PRD Section 34.3 & 37.2)
            NotificationService.notify_user(
                tenant=report_job.tenant,
                user=report_job.user,
                notification_type=NotificationType.REPORT_READY,
                title=f'{report_job.get_report_type_display()} Concluído',
                message=f'Seu relatório em formato {report_job.export_format} com {row_count} registros foi gerado com sucesso.',
                payload={
                    'report_job_id': str(report_job.pk),
                    'download_url': report_job.get_download_url(),
                    'row_count': row_count,
                }
            )
            logger.info('ReportJob %s concluído com sucesso (%d registros)', report_job.pk, row_count)

        except Exception as e:
            logger.exception('Falha ao processar ReportJob %s: %s', report_job.pk, e)
            report_job.status = ReportJobStatus.FAILED
            report_job.error_message = str(e)
            report_job.completed_at = timezone.now()
            report_job.save(update_fields=['status', 'error_message', 'completed_at'])

            NotificationService.notify_user(
                tenant=report_job.tenant,
                user=report_job.user,
                notification_type=NotificationType.REPORT_FAILED,
                title=f'Falha no Relatório: {report_job.get_report_type_display()}',
                message=f'Ocorreu um erro durante a geração do relatório: {str(e)}',
                payload={'report_job_id': str(report_job.pk)}
            )

        return report_job
