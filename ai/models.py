'''
Domain models for the Artificial Intelligence (AI) subsystem of SCSI.
Implements AIAuditLog, AIConversation, AIMessage, and AISummary.
Fulfills PRD Sections 19.24 - 19.26, 21.1, 22.11, and Sprint 12 checklist.
'''

from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.utils import timezone
from base.models import TenantModel, TimeStampedModel


class ConversationStatus(models.TextChoices):
    ACTIVE = 'ACTIVE', 'Ativa'
    ARCHIVED = 'ARCHIVED', 'Arquivada'


class MessageRole(models.TextChoices):
    SYSTEM = 'system', 'Sistema'
    USER = 'user', 'Usuário'
    ASSISTANT = 'assistant', 'Assistente'
    TOOL = 'tool', 'Ferramenta'


class SummaryStatus(models.TextChoices):
    PENDING = 'PENDING', 'Pendente'
    PROCESSING = 'PROCESSING', 'Processando'
    COMPLETED = 'COMPLETED', 'Concluído'
    FAILED = 'FAILED', 'Falhou'


class SummaryType(models.TextChoices):
    CLIENT = 'CLIENT', 'Resumo de Cliente'
    POLICY = 'POLICY', 'Resumo de Apólice'
    CLAIM = 'CLAIM', 'Resumo de Sinistro'
    PROPOSAL = 'PROPOSAL', 'Resumo de Proposta'
    NEGOTIATION = 'NEGOTIATION', 'Resumo de Negociação'
    GENERAL = 'GENERAL', 'Resumo Geral'


class AIAuditLog(TenantModel):
    '''
    Audit log for AI tool invocations and graph operations (PRD Section 22.11 item 4).
    Records tool executions, execution times, success status, and parameters
    with sensitive secrets sanitized.
    '''

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='ai_audit_logs',
        verbose_name='Usuário'
    )
    tool_name = models.CharField(
        max_length=100,
        db_index=True,
        verbose_name='Nome da Ferramenta (Tool)'
    )
    tool_params = models.JSONField(
        default=dict,
        blank=True,
        verbose_name='Parâmetros da Chamada (Sanitizados)'
    )
    execution_time_ms = models.PositiveIntegerField(
        default=0,
        verbose_name='Tempo de Execução (ms)'
    )
    success = models.BooleanField(
        default=True,
        db_index=True,
        verbose_name='Sucesso'
    )
    error_message = models.TextField(
        blank=True,
        verbose_name='Mensagem de Erro'
    )
    trace_id = models.CharField(
        max_length=64,
        blank=True,
        db_index=True,
        verbose_name='Trace ID'
    )

    class Meta(TenantModel.Meta):
        verbose_name = 'Log de Auditoria de IA'
        verbose_name_plural = 'Logs de Auditoria de IA'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['tenant', 'tool_name']),
            models.Index(fields=['tenant', 'created_at']),
            models.Index(fields=['trace_id']),
        ]

    def __str__(self):
        return f'{self.tool_name} ({self.tenant.name}) - {"OK" if self.success else "ERRO"}'


class AIConversation(TenantModel):
    '''
    Conversation session between a tenant user and the AI assistant.
    Scoped by tenant and user (PRD Section 19.24).
    '''

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='ai_conversations',
        verbose_name='Usuário'
    )
    title = models.CharField(
        max_length=255,
        default='Nova Conversa',
        verbose_name='Título da Sessão'
    )
    status = models.CharField(
        max_length=20,
        choices=ConversationStatus.choices,
        default=ConversationStatus.ACTIVE,
        db_index=True,
        verbose_name='Status'
    )
    graph_version = models.CharField(
        max_length=50,
        default='v1',
        verbose_name='Versão do Grafo LangGraph'
    )

    class Meta(TenantModel.Meta):
        verbose_name = 'Conversa com IA'
        verbose_name_plural = 'Conversas com IA'
        ordering = ['-updated_at']
        indexes = [
            models.Index(fields=['tenant', 'user', 'status']),
            models.Index(fields=['tenant', 'updated_at']),
        ]

    def __str__(self):
        return f'{self.title} ({self.user.email})'

    @property
    def is_active(self) -> bool:
        return self.status == ConversationStatus.ACTIVE

    @property
    def is_archived(self) -> bool:
        return self.status == ConversationStatus.ARCHIVED

    def archive(self):
        self.status = ConversationStatus.ARCHIVED
        self.save(update_fields=['status', 'updated_at'])

    @property
    def messages_count(self) -> int:
        return self.messages.count()

    def get_last_message(self):
        return self.messages.order_by('-created_at').first()


class AIMessage(TimeStampedModel):
    '''
    Single message within an AI conversation (PRD Section 19.25).
    Stores role, content, tool metadata, and token usage.
    '''

    conversation = models.ForeignKey(
        AIConversation,
        on_delete=models.CASCADE,
        related_name='messages',
        verbose_name='Conversa'
    )
    role = models.CharField(
        max_length=20,
        choices=MessageRole.choices,
        db_index=True,
        verbose_name='Papel (Role)'
    )
    content = models.TextField(
        verbose_name='Conteúdo'
    )
    tool_name = models.CharField(
        max_length=100,
        blank=True,
        verbose_name='Nome da Tool (se aplicável)'
    )
    tool_metadata = models.JSONField(
        default=dict,
        blank=True,
        verbose_name='Metadados da Tool'
    )
    token_usage = models.JSONField(
        default=dict,
        blank=True,
        verbose_name='Consumo de Tokens'
    )

    class Meta:
        verbose_name = 'Mensagem de IA'
        verbose_name_plural = 'Mensagens de IA'
        ordering = ['created_at']
        indexes = [
            models.Index(fields=['conversation', 'created_at']),
            models.Index(fields=['role']),
        ]

    def __str__(self):
        return f'{self.role}: {self.content[:40]}'

    @property
    def is_user(self) -> bool:
        return self.role == MessageRole.USER

    @property
    def is_assistant(self) -> bool:
        return self.role == MessageRole.ASSISTANT

    @property
    def is_tool(self) -> bool:
        return self.role == MessageRole.TOOL

    @property
    def is_system(self) -> bool:
        return self.role == MessageRole.SYSTEM


class AISummary(TenantModel):
    '''
    Asynchronously generated AI summary for clients, policies, claims, or CRM opportunities.
    Fulfills PRD Section 19.26 and RF-13.
    '''

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='ai_summaries',
        verbose_name='Usuário Solicitante'
    )
    content_type = models.ForeignKey(
        ContentType,
        on_delete=models.CASCADE,
        verbose_name='Tipo de Conteúdo'
    )
    object_id = models.PositiveIntegerField(
        verbose_name='ID do Objeto'
    )
    content_object = GenericForeignKey(
        'content_type',
        'object_id'
    )
    summary_type = models.CharField(
        max_length=50,
        choices=SummaryType.choices,
        default=SummaryType.GENERAL,
        db_index=True,
        verbose_name='Tipo de Resumo'
    )
    content = models.TextField(
        blank=True,
        verbose_name='Conteúdo do Resumo'
    )
    status = models.CharField(
        max_length=20,
        choices=SummaryStatus.choices,
        default=SummaryStatus.PENDING,
        db_index=True,
        verbose_name='Status do Processamento'
    )
    model_name = models.CharField(
        max_length=100,
        default='gpt-5.5-mini',
        verbose_name='Modelo Utilizado'
    )
    prompt_version = models.CharField(
        max_length=50,
        default='v1',
        verbose_name='Versão do Prompt'
    )
    task_id = models.CharField(
        max_length=255,
        blank=True,
        verbose_name='ID da Tarefa Celery'
    )
    generated_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name='Gerado em'
    )
    error_code = models.CharField(
        max_length=100,
        blank=True,
        verbose_name='Código de Erro'
    )
    error_message = models.TextField(
        blank=True,
        verbose_name='Detalhes da Falha / Mensagem de Erro'
    )

    class Meta(TenantModel.Meta):
        verbose_name = 'Resumo Inteligente (IA)'
        verbose_name_plural = 'Resumos Inteligentes (IA)'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['tenant', 'content_type', 'object_id']),
            models.Index(fields=['tenant', 'status']),
            models.Index(fields=['task_id']),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['tenant', 'content_type', 'object_id', 'summary_type'],
                condition=models.Q(status__in=['PENDING', 'PROCESSING']),
                name='unique_pending_ai_summary_per_object'
            )
        ]

    def __str__(self):
        return f'{self.get_summary_type_display()} - {self.content_type.model} #{self.object_id} ({self.status})'

    @property
    def is_pending(self) -> bool:
        return self.status == SummaryStatus.PENDING

    @property
    def is_processing(self) -> bool:
        return self.status == SummaryStatus.PROCESSING

    @property
    def is_completed(self) -> bool:
        return self.status == SummaryStatus.COMPLETED

    @property
    def is_failed(self) -> bool:
        return self.status == SummaryStatus.FAILED
