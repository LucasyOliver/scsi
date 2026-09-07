# Documentação de Arquitetura do Sistema (Architecture Blueprint) — SCSI

Este documento consolida a arquitetura técnica, os padrões estruturais, o fluxo de dados e os princípios operacionais do **Sistema de Gestão para Corretora de Seguros Inteligente (SCSI)**, com base nas Seções 2, 14, 15, 16, 17, 21, 24, 25 e 26 do `PRD.md`.

---

## 1. Visão Geral e Topologia em Contêineres

O SCSI opera como um sistema distribuído conteinerizado em Docker (Compose para desenvolvimento, Swarm para produção):

```text
                                     [ Usuários Web ]
                                            │
                                            ▼ HTTPS (443)
                             ┌──────────────────────────────┐
                             │        Cloudflare DNS        │
                             └──────────────┬───────────────┘
                                            │
                                            ▼
                             ┌──────────────────────────────┐
                             │       Traefik Proxy v3       │ (traefik_public, scsi_v1_egress)
                             │  (Let's Encrypt Wildcard)    │
                             └──────────────┬───────────────┘
                                            │ HTTP
                                            ▼
        ┌────────────────────────────────────────────────────────────────────────┐
        │                        Rede: scsi_v1_internal                          │
        │                                                                        │
        │   ┌─────────────────────┐                   ┌──────────────────────┐   │
        │   │   Django App Web    │ ◄─ [HTTP Stream] ─┤   Frontend UI        │   │
        │   │   (Gunicorn / CBVs) │                   │  (Tailwind / Inter)  │   │
        │   └──────────┬──────────┘                   └──────────────────────┘   │
        │              │                                                         │
        │              ├───────────────────┬───────────────────┐                 │
        │              ▼                   ▼                   ▼                 │
        │      ┌───────────────┐   ┌───────────────┐   ┌───────────────┐         │
        │      │  PostgreSQL   │   │   RabbitMQ    │   │  Redis Cache  │         │
        │      │ (Shared DB)   │   │ (AMQP Broker) │   │  & Celery Res │         │
        │      └───────▲───────┘   └───────┬───────┘   └───────▲───────┘         │
        │              │                   │                   │                 │
        │              │                   ▼                   │                 │
        │              │           ┌───────────────┐           │                 │
        │              └───────────┤ Celery Worker │───────────┘                 │
        │                          │ & Celery Beat │                             │
        │                          └───────┬───────┘                             │
        └──────────────────────────────────┼─────────────────────────────────────┘
                                           │
                                           ▼ (scsi_v1_egress)
                             ┌──────────────────────────────┐
                             │     OpenAI GPT-5.5-mini      │
                             └──────────────────────────────┘
```

---

## 2. Isolamento Multi-Tenant em Múltiplas Camadas

O SCSI adota o modelo **Shared Database / Shared Schema**, garantindo isolamento absoluto de ponta a ponta sem o overhead de múltiplos schemas ou bancos:

1. **Camada 1 — Resolução de Contexto (`tenants.middleware.TenantMiddleware`):**
   - Intercepta a requisição HTTP.
   - Extrai o tenant ativo da sessão segura ou da URL/subdomínio validado contra as `TenantMembership` ativas do usuário.
   - Popula `request.tenant` e `request.tenant_membership`.
2. **Camada 2 — Permissões de Acesso (`tenants.permissions`):**
   - Garante que apenas usuários autenticados com vínculo ativo no tenant possam acessar rotas protegidas.
3. **Camada 3 — Managers e QuerySets (`base.models.TenantModel`):**
   - Todos os modelos de negócio herdam de `TenantModel`, incorporando a FK `tenant`.
   - Método `.for_tenant(tenant)` implementado em `TenantManager`.
   - Bloqueio estrito de queries globais como `objects.all()` em caminhos de requisição de usuário.
4. **Camada 4 — Camada de Serviços (`services.py`):**
   - Mutação de dados transacionais delegada para serviços que recebem o `tenant` explicitamente.
   - Validação cruzada de relacionamentos (ex.: impedir que uma proposta do Tenant A associe um cliente do Tenant B).
5. **Camada 5 — Tasks Assíncronas e Agentes de IA:**
   - Tasks Celery recebem `tenant_id` e restauram o contexto com validação de existência.
   - Tools de LangChain filtram dados unicamente através de services com escopo de tenant.

---

## 3. Estrutura Modular de Apps Django

A arquitetura lógica é distribuída em 13 apps com responsabilidades bem delineadas:

| App | Domínio / Responsabilidade |
|---|---|
| `core` | Configurações centrais, URLs raiz, views de healthcheck (`/health/`), handlers de erro |
| `base` | Modelos base abstratos (`TimeStampedModel`, `TenantModel`), managers globais, utilidades |
| `accounts` | `CustomUser`, autenticação por email, fluxo de recuperação de senha |
| `tenants` | Cadastro de corretoras (`Tenant`), vínculos (`TenantMembership`), middleware e context processors |
| `clients` | Gestão de clientes (pessoas físicas e jurídicas) e seus dados cadastrais |
| `insurers` | Cadastro de seguradoras parceiras |
| `insurance` | Ramos (`InsuranceBranch`), propostas (`Proposal`), apólices (`Policy`), itens (`CoveredItem`), coberturas (`Coverage`), renovações e endossos |
| `claims` | Registro, regulação e histórico de sinistros |
| `crm` | Funis de vendas (`Pipeline`), etapas (`PipelineStage`), negociações e movimentações |
| `commissions` | Hierarquia comercial (`Agent`, `Producer`), regras de repasse, comissões e liquidações financeiras |
| `files` | Armazenamento de anexos protegidos, validação de mimetype/tamanho, streaming autorizado |
| `reports` | Geração assíncrona de relatórios e exportações (PDF via ReportLab e planilhas CSV) |
| `notifications` | Sistema de notificações internas para usuários (web badges e avisos) |
| `ai` | Grafos LangGraph, prompts versionados, tools de consulta e chat com streaming |

---

## 4. Arquitetura do Subsistema de Inteligência Artificial

O subsistema de IA opera de forma segura e não confiável:
- **Motor:** OpenAI GPT-5.5-mini via LangChain 1.x e LangGraph.
- **Grafo de Execução:** Orquestra a recepção da pergunta do usuário, o planejamento de ferramentas necessárias, a invocação controlada de tools e a síntese final.
- **Tools Seguras:**
  - `search_client`, `search_proposals`, `search_policies`, `search_claims`, `search_negotiations`, `get_relationship_summary`.
  - Cada tool executa consultas unicamente através da camada de serviços do Django, injetando `tenant_id` fixado pela sessão.
- **Streaming de Resposta:** `StreamingHttpResponse` nativo do Django, transmitindo tokens em Server-Sent Events e persistindo a mensagem final no modelo `AIMessage`.
- **Prevenção de Injeção:** Qualquer entrada do usuário é tratada como dado não executável; Markdown gerado é higienizado com `bleach` antes da exibição.

---

## 5. Arquitetura de Filas e Tarefas Assíncronas (Celery)

- **Broker de Mensagens:** RabbitMQ 3.x com AMQP.
- **Result Backend e Cache:** Redis 7.x com namespaces específicos (`scsi:{tenant_id}:...`).
- **Containers Especializados:**
  - `celery_worker`: Processamento de tarefas assíncronas (resumos de IA, relatórios em PDF, emails, notificações).
  - `celery_beat`: Agendamento periódico de rotinas (lembretes de renovação de apólices, limpeza de dados temporários).
- **Conexão e Segurança:** Worker e beat conectam-se estritamente à rede interna `scsi_v1_internal`.

---

## 6. Topologia de Redes e Infraestrutura Docker Swarm

1. **`traefik_public` (Overlay / Externa):**
   - Rede de entrada que conecta a internet pública exclusivamente ao container do Traefik.
2. **`scsi_v1_internal` (Overlay / Interna):**
   - Comunicação privada entre Traefik, Django Web App, PostgreSQL, RabbitMQ e Redis.
   - Nenhuma porta de banco ou fila é exposta no host da VPS.
3. **`scsi_v1_egress` (Overlay / Saída Restrita):**
   - Utilizada pelos containers que precisam acessar serviços externos (Traefik para ACME/Cloudflare, Celery worker/App para OpenAI e envio de emails).

---

## 7. Governança e Administração Técnica (Django Admin)

- **Branding Personalizado:** Painel administrativo unificado sob o título *SCSI Digital — Administração* e título de índice *Painel de Controle e Gestão Multi-Tenant*.
- **Tenant Scoping no Admin:** Usuários staff que não possuem perfil de superusuário têm sua navegação e formulários restritos ao tenant ativo (`TenantModelAdmin` e `TenantTabularInline`). Chaves estrangeiras e seletores de formulários bloqueiam visibilidade e vinculação de registros de outros tenants.
- **Painel Celery Restrito:** O `dj-celery-panel` (`/admin/celery/`) é protegido para exibição e consumo exclusivo de superusuários técnicos (`REQUIRE_SUPERUSER=True`), impedindo vazamento de telemetria operacional a usuários de negócio.

---

## 8. Interface do Usuário e Padrões Visuais (ConcreteOS)

- **Design System:** Implementado com base na especificação de design ConcreteOS (`design_system/design-system.html`).
- **Estados Visuais Padronizados:** Telas transacionais implementam estados de loading não-bloqueante, empty states orientativos com CTA, badges semânticos de status e páginas de erro customizadas (403 Acesso Negado, 404 Não Encontrado e 500 Falha de Servidor).
- **Acessibilidade e Responsividade:** Suporte completo a leitores de tela com landmarks ARIA (`banner`, `main`, `contentinfo`), atalho skip to content (`#main-content`), navegação móvel retrátil com menu gaveta e alertas dismissíveis com feedback em tempo real.

