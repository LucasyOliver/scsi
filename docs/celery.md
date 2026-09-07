# Celery, Filas e Tarefas Assíncronas — SCSI

O processamento assíncrono e periódico do SCSI é suportado por uma infraestrutura baseada em **Celery 5.x**, com **RabbitMQ** como message broker de alta confiabilidade e **Redis** como backend de resultados e cache (ADR-005 e Seções 24, 28 e 43 do PRD).

```mermaid
graph LR
    subgraph Django App
        view[Views / Services] -->|Enfileira Tarefa| broker[(RabbitMQ AMQP<br/>Broker)]
    end
    
    subgraph Celery Infrastructure
        beat[Celery Beat<br/>Scheduler] -->|Dispara Tarefas Periódicas| broker
        broker -->|Fila 'default'| w1[Worker Default]
        broker -->|Fila 'reports'| w2[Worker Reports]
        broker -->|Fila 'ai'| w3[Worker AI]
        broker -->|Fila 'notifications'| w4[Worker Notifications]
    end
    
    w1 & w2 & w3 & w4 -->|Grava Resultados| redis[(Redis 7.x<br/>Result Backend)]
    w1 & w2 & w3 & w4 -->|Persiste Entidades| postgres[(PostgreSQL<br/>Shared DB)]
```

---

## 1. Arquitetura e Componentes

1. **RabbitMQ 3.x (Broker):**
   - Protocolo AMQP 0-9-1 com confirmação de entrega de mensagens (*publisher confirms*).
   - Filas duráveis para garantia de não-perda de tarefas em caso de reinício de nós.
2. **Redis 7.x (Result Backend & Cache):**
   - Armazena metadados e status de tarefas (`PENDING`, `STARTED`, `SUCCESS`, `FAILURE`).
   - TTL de expiração configurado para 24 horas (`CELERY_RESULT_EXPIRES = 86400`).
   - Namespace separado para cache de dashboard (`scsi:cache:...`).
3. **Contêineres Especializados:**
   - **`celery_worker`:** Processa o consumo das filas de tarefas.
   - **`celery_beat`:** Dispara tarefas periódicas com base em horários agendados.
   - **Regra de Ouro da Arquitetura:** Nem o worker nem o beat executam `migrate` e nenhum deles possui conexão com a rede externa `traefik_public`.

---

## 2. Padrão de Tarefas: `SCSIBaseTask`

Todas as tarefas críticas herdam de [`core.celery_base.SCSIBaseTask`](file:///home/lucas/projetos/django/scsi/core/celery_base.py), implementando resiliência uniforme:

```python
class SCSIBaseTask(Task):
    autoretry_for = (OperationalError, DatabaseError, ConnectionError)
    retry_backoff = True
    retry_backoff_max = 600  # Máximo de 10 minutos entre retentativas
    retry_jitter = True      # Variação aleatória para evitar thundering herd
    max_retries = 5
```

### Timeouts Explícitos:
- **`soft_time_limit = 240s` (4 minutos):** Dispara a exceção `SoftTimeLimitExceeded` na tarefa, permitindo cleanup ordenado de recursos e registro de log antes da interrupção.
- **`time_limit = 300s` (5 minutos):** Timeout rígido que envia `SIGKILL` caso a tarefa permaneça presa em operações de I/O não responsivas.

---

## 3. Roteamento de Filas (`CELERY_TASK_ROUTES`)

Para evitar que tarefas pesadas (ex.: relatórios em PDF de milhares de linhas ou chamadas de LLM) bloqueiem tarefas críticas e rápidas (ex.: envio de e-mails), as tarefas são segmentadas em filas dedicadas:

| Fila | Finalidade | Exemplos de Tarefas |
|---|---|---|
| `default` | Tarefas gerais de manutenção | Operações de rotina do sistema |
| `reports` | Geração de PDFs e CSVs | `generate_report_job_task`, `cleanup_expired_reports_task` |
| `ai` | Resumos e processamento de LLM | `generate_summary_task`, `process_ai_document_task` |
| `notifications` | Envio de mensagens e e-mails | `send_notification_task`, `send_email_task` |

---

## 4. Agendador Periódico (`CELERY_BEAT_SCHEDULE`)

O Celery Beat mantém agendamentos cron que são despachados para o broker de acordo com o fuso horário oficial (`America/Sao_Paulo`):

```python
CELERY_BEAT_SCHEDULE = {
    'check-upcoming-renewals-daily': {
        'task': 'insurance.tasks.check_upcoming_renewals_task',
        'schedule': crontab(hour=8, minute=0),  # Diariamente às 08:00
        'options': {'queue': 'default'},
    },
    'cleanup-expired-reports-daily': {
        'task': 'reports.tasks.cleanup_expired_reports_task',
        'schedule': crontab(hour=0, minute=0),  # Diariamente à meia-noite
        'options': {'queue': 'reports'},
    },
}
```

---

## 5. Monitoramento com `dj-celery-panel`

O sistema integra o pacote `dj-celery-panel` no Django Admin:
- **URL de Acesso:** `/admin/celery/`
- **Controle de Acesso:** Protegido por `DJ_CELERY_PANEL_SETTINGS = {'REQUIRE_SUPERUSER': True}`.
- **Funcionalidades:** Visualização em tempo real de workers ativos, tarefas em fila, taxa de processamento e latência de broker sem necessidade de expor portas administrativas adicionais.
