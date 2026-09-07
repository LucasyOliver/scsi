# Subsistema de Inteligência Artificial — SCSI

O subsistema de IA do SCSI foi desenhado para atuar como um copiloto inteligente e seguro para os corretores e operadores de seguros. Em conformidade com o **RF-24**, **RF-25**, **ADR-006** e **ADR-013**, o sistema adota arquitetura baseada em **LangGraph**, **LangChain 1.x** e modelos **OpenAI (GPT-5.5-mini)**.

```mermaid
sequenceDiagram
    autonumber
    actor Usuario as Corretor / Operador
    participant Web as Django Web (Gunicorn)
    participant Orchestrator as LangGraph Agent
    participant Tools as Deterministic Tools
    participant Services as Domain Services (ORM)
    participant LLM as OpenAI (gpt-5.5-mini)
    participant DB as PostgreSQL

    Usuario->>Web: Pergunta via Chat (HTTP POST / Stream)
    Web->>Orchestrator: Executa grafo com tenant_id & histórico
    Orchestrator->>LLM: Analisa prompt de sistema e intenção
    LLM-->>Orchestrator: Solicita Tool Call (ex: search_policies)
    Orchestrator->>Tools: Executa Tool com tenant_id injetado
    Tools->>Services: Consulta segura no banco
    Services->>DB: Query indexada por tenant_id
    DB-->>Services: Dados do segurado/apólice
    Services-->>Tools: Entidades serializadas
    Tools-->>Orchestrator: Resultado determinístico
    Orchestrator->>LLM: Fornece observação da Tool
    LLM-->>Web: Stream de tokens (Server-Sent Events)
    Web-->>Usuario: Resposta transmitida em tempo real
    Web->>DB: Persiste AIMessage e grava AIAuditLog
```

---

## 1. Princípios de Segurança e Design de IA

1. **Isolamento Absoluto de Dados:** O modelo de IA nunca recebe dados fora do escopo do `tenant_id` ativo da sessão.
2. **Tools Conectadas aos Services (ADR-006):** O LLM nunca executa SQL direto nem queries genéricas. Todas as tools chamam métodos da camada de serviço do Django já testados e validados.
3. **Não-Executabilidade:** Nenhuma saída gerada pelo LLM é interpretada como instrução de sistema ou código executável.
4. **Sanitização de Saída:** O conteúdo Markdown gerado é higienizado com biblioteca `bleach` no frontend para neutralizar tentativas de injeção XSS.
5. **Auditoria Integral:** Toda chamada de ferramenta e interação com a API de IA gera um registro persistido em `AIAuditLog`.

---

## 2. Catálogo de Tools Determinísticas

As ferramentas são registradas no orquestrador utilizando o decorator `@tool` do LangChain e recebem o contexto de tenant via injeção controlada:

| Tool | Finalidade | Parâmetros | Dados Retornados |
|---|---|---|---|
| `search_client` | Localizar segurados por nome, CPF ou CNPJ | `query: str` | Lista de clientes encontrados no tenant |
| `search_policies` | Buscar apólices por número, seguradora ou status | `query: str`, `status: Optional[str]` | Apólices, vigências, prêmios e coberturas |
| `search_proposals` | Consultar propostas comerciais em andamento | `query: str` | Propostas, seguradora e status |
| `search_claims` | Rastrear sinistros e status de regulação | `query: str` | Sinistros, valores e andamento |
| `search_negotiations`| Consultar negociações no funil comercial | `query: str`, `stage: Optional[str]` | Oportunidades no CRM e valores previstos |
| `get_relationship_summary`| Obter visão consolidada 360° do segurado | `client_id: int` | Total de apólices, sinistros, histórico e pendências |

---

## 3. Resumos Inteligentes Assíncronos (`AISummary` — RF-24)

O SCSI disponibiliza a ação **Resumir com IA** em cinco entidades principais:
1. **Cliente:** Análise de perfil de risco, apólices ativas e histórico de sinistralidade.
2. **Apólice:** Síntese de vigência, coberturas contratadas, limites de indenização e franquias.
3. **Sinistro:** Linha do tempo da ocorrência, documentação entregue e pendências para regulação.
4. **Proposta:** Comparativo de condições comerciais e coberturas cotadas.
5. **Negociação:** Resumo das dores do cliente, objeções e próximos passos comerciais.

### Fluxo de Execução:
- A requisição dispara uma task Celery assíncrona (`generate_summary_task`) na fila dedicada `ai`.
- A interface exibe estado de loading não-bloqueante (`is_processing=True`).
- O resumo gerado é salvo na tabela `ai_aisummary` com vínculo polimórfico (`ContentType` + `object_id`), modelo utilizado e carimbo de data.

---

## 4. Chat Conversacional com Streaming HTTP (`AIConversation` — RF-25)

A interface de chat lateral permite suporte contínuo em linguagem natural sobre o portfólio da corretora.

- **Persistência de Sessões:** Múltiplas conversas salvas em `AIConversation`, isoladas por usuário e tenant.
- **Transmissão de Tokens (ADR-013):** Utiliza `StreamingHttpResponse` nativo do Django com chunking em Server-Sent Events (SSE). Evita a necessidade de WebSockets complexos e simplifica o tráfego através do Traefik.
- **Histórico Contextual:** Mensagens anteriores (`AIMessage`) são carregadas como histórico da conversa no LangGraph, permitindo diálogos contextualizados de múltiplos turnos.

---

## 5. Auditoria, Métricas e Resiliência

O modelo [`AIAuditLog`](file:///home/lucas/projetos/django/scsi/ai/models.py) armazena:
- `tenant_id` e `user_id`;
- `tool_name` e `tool_params` (parâmetros anonimizados quando sensíveis);
- `execution_time_ms`: Tempo de resposta em milissegundos;
- `success`: Booleano indicando êxito da execução;
- `error_message`: Mensagem de erro e código de exceção quando houver falha;
- `trace_id`: UUID para correlação com logs de aplicação.

### Tratamento de Rate Limits (HTTP 429) e Timeouts:
- Políticas de retry com backoff exponencial configuradas no cliente OpenAI.
- Mensagem amigável ao usuário quando houver esgotamento de quota ou indisponibilidade temporária do provedor.
