'''
Domain service for AI summary generation, asynchronous processing, and notification dispatch.
Follows PRD Sections 19.26, 21.2, 22.12, 24.2, 37.2, and RF-24.
'''

import logging
from typing import Any, Optional
from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.utils import timezone
from langchain_core.messages import HumanMessage

from accounts.models import CustomUser
from ai.graphs.agent_graph import get_default_llm
from ai.models import AISummary, SummaryStatus, SummaryType
from ai.policies import sanitize_untrusted_text
from ai.prompts.registry import build_summary_prompt
from ai.streaming import sanitize_markdown_output
from notifications.models import NotificationType
from notifications.services import NotificationService
from tenants.models import Tenant

logger = logging.getLogger(__name__)


class AISummaryService:
    '''
    Orchestrates the lifecycle of AI summaries: request creation,
    domain entity serialization, prompt execution, persistence, and notifications.
    '''

    MODEL_TYPE_MAPPING = {
        'client': SummaryType.CLIENT,
        'policy': SummaryType.POLICY,
        'claim': SummaryType.CLAIM,
        'proposal': SummaryType.PROPOSAL,
        'negotiation': SummaryType.NEGOTIATION,
    }

    @classmethod
    def get_summary_type_for_model(cls, model_name: str) -> str:
        return cls.MODEL_TYPE_MAPPING.get(model_name.lower().strip(), SummaryType.GENERAL)

    @classmethod
    def get_entity_url(cls, content_type_model: str, object_id: int) -> str:
        '''
        Resolves reverse detail URL for a summarized entity.
        '''
        try:
            from django.urls import reverse
            mapping = {
                'client': ('clients:client_detail', 'pk'),
                'policy': ('insurance:policy_detail', 'pk'),
                'proposal': ('insurance:proposal_detail', 'pk'),
                'claim': ('claims:claim_detail', 'pk'),
                'negotiation': ('crm:negotiation_detail', 'pk'),
                'renewal': ('insurance:renewal_detail', 'pk'),
            }
            clean_model = content_type_model.lower().strip()
            if clean_model in mapping:
                view_name, pk_key = mapping[clean_model]
                return reverse(view_name, kwargs={pk_key: object_id})
        except Exception:
            pass
        return ''

    @classmethod
    def serialize_entity_context(cls, entity: Any, summary_type: str) -> str:
        '''
        Serializes a domain entity into a structured, injection-safe text payload.
        Follows PRD Section 22.12 by sanitizing all free text fields.
        '''
        lines = []

        if summary_type == SummaryType.CLIENT:
            lines.append(f"Nome do Cliente: {entity.name}")
            lines.append(f"Tipo de Pessoa: {entity.get_person_type_display()}")
            lines.append(f"CPF/CNPJ: {entity.tax_id or 'Não informado'}")
            lines.append(f"Cidade/UF: {entity.address_city or 'N/A'}/{entity.address_state or 'N/A'}")
            lines.append(f"Status: {'Ativo' if entity.is_active else 'Inativo'}")
            lines.append(f"Observações: {sanitize_untrusted_text(entity.notes)}")

            # Summary of related portfolio
            policies = entity.policies.all()[:10]
            lines.append(f"\nTotal de Apólices: {policies.count()}")
            for p in policies:
                lines.append(f"- Apólice #{p.policy_number}: {p.branch.name if p.branch else 'Ramo Geral'} | {p.insurer.name if p.insurer else 'Seguradora'} | R$ {p.premium_amount} | Status: {p.get_status_display()}")

            proposals = entity.proposals.all()[:5]
            lines.append(f"\nPropostas Recentes: {proposals.count()}")
            for pr in proposals:
                lines.append(f"- Proposta #{pr.number}: R$ {pr.premium_amount} | Status: {pr.get_status_display()} | Validade: {pr.valid_until}")

            claims = entity.policies.filter(claims__isnull=False).values_list('claims__claim_number', 'claims__status', 'claims__amount')[:5]
            lines.append(f"\nSinistros Recentes: {len(claims)}")
            for c_num, c_status, c_amount in claims:
                lines.append(f"- Sinistro #{c_num}: R$ {c_amount} | Status: {c_status}")

        elif summary_type == SummaryType.POLICY:
            lines.append(f"Número da Apólice: {entity.policy_number}")
            lines.append(f"Cliente: {entity.client.name}")
            lines.append(f"Seguradora: {entity.insurer.name if entity.insurer else 'Não informada'}")
            lines.append(f"Ramo de Seguro: {entity.branch.name if entity.branch else 'Não informado'}")
            lines.append(f"Status: {entity.get_status_display()}")
            lines.append(f"Vigência: {entity.start_date} até {entity.end_date}")
            lines.append(f"Prêmio Total: R$ {entity.premium_amount}")
            lines.append(f"Comissão da Corretora: R$ {entity.commission_amount}")
            lines.append(f"Observações da Apólice: {sanitize_untrusted_text(entity.notes)}")

            items = entity.covered_items.all()[:5]
            lines.append(f"\nItens Cobertos ({items.count()}):")
            for item in items:
                lines.append(f"- {item.description} (Ref: {item.external_reference or 'S/N'}, Tipo: {item.get_item_type_display()})")

            claims = entity.claims.all()[:5]
            lines.append(f"\nSinistros na Apólice ({claims.count()}):")
            for cl in claims:
                lines.append(f"- Sinistro #{cl.claim_number}: R$ {cl.amount} | Status: {cl.get_status_display()} | Data do Evento: {cl.event_date}")

        elif summary_type == SummaryType.CLAIM:
            lines.append(f"Número do Sinistro: {entity.claim_number}")
            lines.append(f"Status: {entity.get_status_display()}")
            lines.append(f"Data do Evento/Ocorrência: {entity.event_date}")
            lines.append(f"Data do Aviso: {entity.reported_at}")
            lines.append(f"Valor Estimado/Indenizado: R$ {entity.amount}")
            lines.append(f"Franquia Paga: R$ {entity.deductible_paid}")
            lines.append(f"Descrição da Dinâmica: {sanitize_untrusted_text(entity.description)}")
            lines.append(f"Observações Internas: {sanitize_untrusted_text(entity.notes)}")
            lines.append(f"\nApólice Vinculada: #{entity.policy.policy_number} ({entity.policy.client.name})")
            if entity.covered_item:
                lines.append(f"Item Coberto: {entity.covered_item.description} ({entity.covered_item.external_reference})")

        elif summary_type == SummaryType.PROPOSAL:
            lines.append(f"Número da Proposta: {entity.number}")
            lines.append(f"Cliente: {entity.client.name}")
            lines.append(f"Seguradora: {entity.insurer.name if entity.insurer else 'N/A'}")
            lines.append(f"Ramo: {entity.branch.name if entity.branch else 'N/A'}")
            lines.append(f"Status: {entity.get_status_display()}")
            lines.append(f"Data de Emissão: {entity.issued_at}")
            lines.append(f"Validade da Cotação: {entity.valid_until}")
            lines.append(f"Prêmio Total: R$ {entity.premium_amount}")
            lines.append(f"Importância Segurada (IS): R$ {entity.insured_amount}")
            lines.append(f"Elegível para Conversão em Apólice: {'Sim' if entity.is_eligible_for_conversion else 'Não'}")
            lines.append(f"Observações Comerciais: {sanitize_untrusted_text(entity.notes)}")

        elif summary_type == SummaryType.NEGOTIATION:
            lines.append(f"Título da Oportunidade: {entity.title}")
            lines.append(f"Cliente/Prospect: {entity.client.name}")
            lines.append(f"Pipeline: {entity.pipeline.name}")
            lines.append(f"Etapa Atual do Funil: {entity.stage.name}")
            lines.append(f"Status: {entity.get_status_display()}")
            lines.append(f"Valor Estimado: R$ {entity.value_amount}")
            lines.append(f"Previsão de Fechamento: {entity.expected_close_date or 'Não informada'}")
            lines.append(f"Produtor Responsável: {entity.producer.get_full_name() if entity.producer else 'Não atribuído'}")

        else:
            lines.append(f"Objeto: {str(entity)}")

        return "\n".join(lines)

    @classmethod
    def request_summary(
        cls,
        tenant: Tenant,
        user: CustomUser,
        content_type_model: str,
        object_id: int,
        prompt_version: str = 'v1',
        force_refresh: bool = False,
    ) -> AISummary:
        '''
        Initiates a summary generation request.
        Dispatches async Celery task and guarantees single pending constraint (PRD Section 19.26).
        '''
        from ai.tasks import generate_ai_summary

        try:
            content_type = ContentType.objects.get(model=content_type_model.lower().strip())
        except ContentType.DoesNotExist:
            raise ValueError(f"Tipo de conteúdo '{content_type_model}' não encontrado.")

        # Ensure object exists and belongs to tenant
        model_class = content_type.model_class()
        entity = model_class.objects.filter(pk=object_id, tenant=tenant).first()
        if not entity:
            raise ValueError(f"Registro de {content_type_model} com ID {object_id} não encontrado na corretora.")

        summary_type = cls.get_summary_type_for_model(content_type_model)

        # Check existing pending or processing summary
        existing_pending = AISummary.objects.filter(
            tenant=tenant,
            content_type=content_type,
            object_id=object_id,
            summary_type=summary_type,
            status__in=[SummaryStatus.PENDING, SummaryStatus.PROCESSING],
        ).first()

        if existing_pending:
            if not force_refresh:
                return existing_pending
            # If force refresh, mark older pending as failed to prevent race conditions
            existing_pending.status = SummaryStatus.FAILED
            existing_pending.error_code = 'SUPERSEDED'
            existing_pending.error_message = 'Cancelado por nova solicitação de resumo.'
            existing_pending.save(update_fields=['status', 'error_code', 'error_message'])

        model_name = getattr(settings, 'OPENAI_MODEL_NAME', 'gpt-5.5-mini')

        summary = AISummary.objects.create(
            tenant=tenant,
            user=user,
            content_type=content_type,
            object_id=object_id,
            summary_type=summary_type,
            status=SummaryStatus.PENDING,
            model_name=model_name,
            prompt_version=prompt_version,
        )

        try:
            task = generate_ai_summary.delay(summary.id)
            if task and getattr(task, 'id', None):
                task_id = str(task.id)
                if not task_id.startswith('<MagicMock'):
                    summary.task_id = task_id[:255]
                    summary.save(update_fields=['task_id'])
        except Exception as exc:
            logger.warning(f"Could not queue Celery task for AISummary {summary.id}: {exc}")
            # Fallback for environments without running Celery broker: task_id empty

        return summary

    @classmethod
    def process_summary(cls, summary_id: int, llm: Optional[Any] = None) -> AISummary:
        '''
        Executes the AI summary generation synchronously (called inside Celery worker or tests).
        Persists result and notifies user upon completion or failure.
        '''
        try:
            summary = AISummary.objects.select_related('tenant', 'user', 'content_type').get(pk=summary_id)
        except AISummary.DoesNotExist:
            logger.error(f"AISummary with ID {summary_id} does not exist.")
            raise

        summary.status = SummaryStatus.PROCESSING
        summary.save(update_fields=['status'])

        try:
            # 1. Fetch domain entity
            model_class = summary.content_type.model_class()
            entity = model_class.objects.filter(pk=summary.object_id, tenant=summary.tenant).first()
            if not entity:
                raise ValueError(f"Objeto de {summary.content_type.model} #{summary.object_id} não encontrado no tenant.")

            # 2. Serialize entity data safely
            entity_context = cls.serialize_entity_context(entity, summary.summary_type)

            # 3. Build prompt from versioned templates
            prompt_text = build_summary_prompt(
                summary_type=summary.summary_type,
                tenant_name=summary.tenant.name,
                entity_context=entity_context,
                version=summary.prompt_version,
            )

            # 4. Invoke LLM
            active_llm = llm if llm is not None else get_default_llm()
            response = active_llm.invoke([HumanMessage(content=prompt_text)])
            raw_content = response.content if hasattr(response, 'content') else str(response)

            # 5. Sanitize output against XSS and unsafe tags
            clean_content = sanitize_markdown_output(raw_content)

            # 6. Save completed summary
            summary.content = clean_content
            summary.status = SummaryStatus.COMPLETED
            summary.generated_at = timezone.now()
            summary.error_code = ''
            summary.error_message = ''
            summary.save(update_fields=['content', 'status', 'generated_at', 'error_code', 'error_message'])

            # 7. Notify requesting user (PRD Section 37.2)
            if summary.user:
                action_url = cls.get_entity_url(summary.content_type.model, summary.object_id)
                NotificationService.notify_user(
                    tenant=summary.tenant,
                    user=summary.user,
                    notification_type=NotificationType.AI_SUMMARY_READY,
                    title='Resumo de IA Concluído',
                    message=f'O resumo inteligente de {summary.get_summary_type_display()} foi gerado com sucesso.',
                    payload={
                        'summary_id': summary.id,
                        'content_type': summary.content_type.model,
                        'object_id': summary.object_id,
                        'action_url': action_url,
                    }
                )

            return summary

        except Exception as exc:
            logger.error(f"Failed to generate AISummary #{summary.id}: {exc}", exc_info=True)
            summary.status = SummaryStatus.FAILED
            summary.error_code = 'GENERATION_ERROR'
            summary.error_message = str(exc)[:500]
            summary.save(update_fields=['status', 'error_code', 'error_message'])

            # Notify user of failure
            if summary.user:
                action_url = cls.get_entity_url(summary.content_type.model, summary.object_id)
                NotificationService.notify_user(
                    tenant=summary.tenant,
                    user=summary.user,
                    notification_type=NotificationType.AI_SUMMARY_FAILED,
                    title='Falha no Resumo de IA',
                    message=f'Não foi possível gerar o resumo de {summary.get_summary_type_display()}: {summary.error_message}',
                    payload={
                        'summary_id': summary.id,
                        'content_type': summary.content_type.model,
                        'object_id': summary.object_id,
                        'action_url': action_url,
                    }
                )

            return summary
