# Diagramas de Arquitetura e Fluxo (Mermaid) — SCSI

Este documento reúne os diagramas visuais modelados em Mermaid demonstrando os principais fluxos operacionais do sistema.

---

## 1. Fluxo de Isolamento Multi-Tenant em Camadas

```mermaid
sequenceDiagram
    autonumber
    actor User as Usuário Autenticado
    participant MW as TenantMiddleware
    participant Perm as TenantAccessPermission
    participant View as Django CBV
    participant Svc as Domain Service
    participant QS as TenantQuerySet
    participant DB as PostgreSQL (Shared DB)

    User->>MW: Requisição HTTP (com Cookie de Sessão)
    MW->>MW: Identifica CustomUser e TenantMembership ativo
    MW->>Perm: Injeta request.tenant e request.tenant_membership
    Perm->>Perm: Valida papel e permissão do usuário no Tenant
    alt Permissão Negada
        Perm-->>User: 403 Forbidden
    else Permissão Concedida
        Perm->>View: Despacha para View
        View->>Svc: Invoca método de serviço passando tenant
        Svc->>QS: Executa query com .for_tenant(tenant)
        QS->>DB: SELECT ... WHERE tenant_id = X
        DB-->>QS: Retorna dados isolados
        QS-->>Svc: QuerySet seguro
        Svc-->>View: Resultado processado
        View-->>User: Renderiza HTML com Design System
    end
```

---

## 2. Processamento Assíncrono com Celery, RabbitMQ e Redis

```mermaid
flowchart TD
    A[Usuário solicita ação demorada na Web] -->|HTTP POST| B[Django App / Gunicorn]
    B -->|Persiste registro preliminar| C[(PostgreSQL)]
    B -->|Publica task com tenant_id| D[RabbitMQ Broker]
    B -->>|Retorna HTTP 202 com Feedback| A
    D -->|Consome mensagem AMQP| E[Celery Worker]
    E -->|Restaura e valida tenant_id| C
    E -->|Gera relatório / resumo / notificação| E
    E -->|Grava resultado e estado final| F[(Redis Result Backend)]
    E -->|Cria notificação de conclusão| C
    A -->|Próxima requisição / polling de status| B
    B -->|Consulta status da task| F
```

---

## 3. Fluxo de Chat com IA e HTTP Streaming

```mermaid
sequenceDiagram
    autonumber
    actor User as Corretor / Operador
    participant App as Django Web View (/ai/chat/stream/)
    participant Graph as LangGraph Agent
    participant Tool as Scoped LangChain Tool
    participant Svc as Django Service Layer
    participant LLM as OpenAI GPT-5.5-mini

    User->>App: Pergunta do Chat (Sessão Autenticada)
    App->>Graph: Inicia grafo com tenant_id e user_id fixados
    Graph->>LLM: Envia histórico e lista de Tools seguras
    LLM-->>Graph: Solicita execução de Tool (ex.: search_policies)
    Graph->>Tool: Invoca Tool com parâmetros e tenant_id seguro
    Tool->>Svc: Consulta service com .for_tenant(tenant)
    Svc-->>Tool: Retorna dados estruturados de apólices
    Tool-->>Graph: Retorna contexto verificado
    Graph->>LLM: Reenvia contexto validado ao modelo
    loop Tokens de Streaming
        LLM-->>Graph: Chunk incremental de texto
        Graph-->>App: Chunk em tempo real
        App-->>User: Server-Sent Chunk via HTTP Streaming
    end
    App->>App: Persiste mensagem final sanitizada em AIMessage
```
