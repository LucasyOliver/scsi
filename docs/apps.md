# Documentação de Módulos e Apps — SCSI

O SCSI é estruturado de forma estritamente modular segundo os padrões de design do Django e os princípios de separação de responsabilidades (SoC). Cada aplicativo encapsula seu domínio de negócio, modelos, formulários, serviços, views baseadas em classe (CBVs) e tarefas assíncronas.

```mermaid
graph TD
    core[core<br/>Infra & Base] --> base[base<br/>Modelos Abstratos]
    accounts[accounts<br/>Autenticação] --> base
    tenants[tenants<br/>Multi-Tenancy] --> base
    
    clients[clients<br/>Segurados] --> tenants
    insurers[insurers<br/>Seguradoras] --> tenants
    insurance[insurance<br/>Apólices & Ramos] --> clients
    insurance --> insurers
    
    claims[claims<br/>Sinistros] --> insurance
    crm[crm<br/>Funil & Negócios] --> clients
    commissions[commissions<br/>Repasses] --> insurance
    
    files[files<br/>Anexos Protegidos] --> tenants
    reports[reports<br/>Exportações & PDF] --> insurance
    notifications[notifications<br/>Alertas Internos] --> tenants
    ai[ai<br/>LangGraph & Chat] --> insurance
    ai --> clients
    ai --> claims
```

---

## 1. `core` — Núcleo do Sistema e Healthcheck

- **Responsabilidade:** Fornecer pontos de entrada globais, views públicas de infraestrutura, verificação de integridade sem dependência de banco de dados e comandos de orquestração de deploy.
- **Principais Componentes:**
  - `HealthCheckView` (`/health/`): Endpoint sem conexão com banco de dados, broker ou cache, retornando HTTP 200 para probes do Traefik e Docker Swarm.
  - `LandingPageView` (`/`): Apresentação institucional, benefícios, planos fictícios (Free ativo, Pro e Enterprise em breve) e CTAs de onboarding.
  - `handlers de erro`: `permission_denied_view` (403), `page_not_found_view` (404) e `server_error_view` (500).
  - `Management Commands`:
    - `migrate_with_lock`: Executa `migrate` utilizando PostgreSQL Advisory Lock (`pg_try_advisory_lock`), garantindo que apenas uma instância aplique migrações concorrentes sem concorrência destrutiva.
    - `wait_for_services`: Verifica disponibilidade de rede e sockets para PostgreSQL, Redis e RabbitMQ com timeout configurável antes de iniciar workers ou web workers.

---

## 2. `base` — Modelos Abstratos e Governança Multi-Tenant

- **Responsabilidade:** Fornecer as classes base para auditoria temporal, isolamento de inquilinos e componentes do Django Admin.
- **Principais Componentes:**
  - `TimeStampedModel`: Modelo abstrato com campos auto-atualizados `created_at` e `updated_at`.
  - `TenantModel`: Extensão de `TimeStampedModel` adicionando chave estrangeira obrigatória para `Tenant` com índice composto `['tenant', 'created_at']` e `TenantManager`.
  - `TenantManager` / `TenantQuerySet`: Adiciona o método de escopo `.for_tenant(tenant)` para queries seguras.
  - `TenantAdminMixin`, `TenantModelAdmin`, `TenantTabularInline`: Base administrativa que aplica filtros de queryset, isolamento de dropdowns foreign key e validações anti-vazamento de dados no Django Admin.

---

## 3. `accounts` — Identidade e Autenticação

- **Responsabilidade:** Gerenciar identidade de usuários com login estrito por endereço de e-mail (ADR-003).
- **Principais Componentes:**
  - `CustomUser`: Usuário personalizado estendendo `AbstractBaseUser` e `PermissionsMixin`. O campo identificador único é `email`.
  - Views de login, logout, alteração de senha e edição de perfil básico.
  - `CustomUserAdmin`: Gestão administrativa no Django Admin com isolamento de usuários para administradores de corretora.

---

## 4. `tenants` — Gestão de Corretoras e Multi-Tenancy

- **Responsabilidade:** Provedor da arquitetura multi-tenant, ciclo de vida das corretoras e autorização baseada em papéis.
- **Principais Componentes:**
  - `Tenant`: Representa a corretora de seguros com `name`, `legal_name`, `tax_id` (CNPJ validado), `slug` e `plan`.
  - `TenantMembership`: Associação entre `CustomUser` e `Tenant`, com os papéis:
    - `OWNER`: Proprietário da corretora com controle total.
    - `ADMIN`: Administrador com poderes de gestão de equipe e configurações.
    - `MANAGER`: Gerente operacional com acesso a comissões e relatórios.
    - `OPERATIONAL`: Operador de backoffice com acesso apenas aos registros de seguros.
  - `TenantMiddleware`: Intercepta requisições HTTP e resolve `request.tenant` e `request.tenant_membership` a partir da sessão validada.
  - `DashboardService`: Agregação de métricas de produção, apólices ativas, renovações e sinistros pendentes, com cache no Redis.
  - `OnboardingView`: Cadastro de nova corretora com validação de unicidade de CNPJ/Razão Social.

---

## 5. `clients` — Gestão de Segurados e Clientes

- **Responsabilidade:** Cadastro unificado de pessoas físicas e jurídicas seguradas.
- **Principais Componentes:**
  - `Client`: Modelo estendendo `TenantModel` com `person_type` (`PF` ou `PJ`), `tax_id` (CPF/CNPJ formatado e validado), dados de contato e endereço.
  - CRUD completo com busca por texto, filtro por tipo e status.

---

## 6. `insurers` — Companhias Seguradoras

- **Responsabilidade:** Cadastro das seguradoras parceiras com as quais a corretora opera.
- **Principais Componentes:**
  - `Insurer`: Armazena razão social, código SUSEP/interno, CNPJ, telefones de assistência 24h e contatos comerciais.

---

## 7. `insurance` — Apólices, Propostas, Ramos e Renovações

- **Responsabilidade:** Coração operacional do sistema, gerenciando o ciclo de vida completo de seguros.
- **Principais Componentes:**
  - `InsuranceBranch`: Ramo de seguro (Automóvel, Vida, Residencial, Saúde, Empresarial, etc.).
  - `Proposal`: Proposta comercial com número, vigência pretendida e valores.
  - `ProposalConversionService`: Serviço transacional que converte propostas elegíveis em apólices ativas com garantia de idempotência via lock lógico e registro de auditoria (`ProposalConversionLog`).
  - `Policy`: Apólice emitida com número oficial, apólice anterior (renovação), vigência e prêmio líquido.
  - `CoveredItem`: Objeto segurado vinculado à proposta ou apólice (veículo, imóvel, frota, vida).
  - `Coverage`: Coberturas contratadas com limite máximo de garantia (LMG) e prêmio específico.
  - `Endorsement`: Modificações contratuais (alteração de endereço, inclusão de coberturas, etc.).
  - `Renewal`: Controle proativo de apólices com vencimento próximo (janela de 30 dias).
  - `check_upcoming_renewals_task`: Rotina Celery Beat periódica para identificar vencimentos e gerar alertas.

---

## 8. `claims` — Gestão de Sinistros

- **Responsabilidade:** Acompanhamento de eventos danosos e regulação junto às seguradoras.
- **Principais Componentes:**
  - `Claim`: Sinistro vinculado à apólice e item coberto com campos de data do evento, aviso, valor estimado, valor indenizado e pagamento de franquia.
  - Estados: `OPEN`, `UNDER_REVIEW`, `APPROVED`, `PAID`, `REJECTED`, `CLOSED`.

---

## 9. `crm` — Funil de Vendas e Negociações

- **Responsabilidade:** Gestão comercial de novas oportunidades de seguros e renovações.
- **Principais Componentes:**
  - `Pipeline`: Funil de vendas parametrizável.
  - `PipelineStage`: Etapas ordenadas do funil (ex.: Prospecção, Cotação, Negociação, Fechamento).
  - `Negotiation`: Oportunidade comercial com valor estimado, probabilidade e data prevista de fechamento.
  - `NegotiationMovement`: Histórico imutável de transições entre etapas com registro do usuário e carimbo de tempo.
  - Visualização Kanban interativa com drag-and-drop seguro e validação de transição no backend.

---

## 10. `commissions` — Repasses e Liquidações Financeiras

- **Responsabilidade:** Gestão de comissionamento da corretora e repasse para produtores e agentes parceiros.
- **Principais Componentes:**
  - `Agent` e `Producer`: Hierarquia de canais e produtores parceiros.
  - `CommissionRule`: Regras dinâmicas de percentual por seguradora, ramo ou produtor.
  - `Commission`: Registro de comissão calculada sobre a apólice.
  - `CommissionSettlement`: Liquidação e aprovação financeira de repasses para pagamento.

---

## 11. `files` — Arquivos e Documentos Protegidos

- **Responsabilidade:** Gestão segura de anexos (propostas assinadas, vistorias, boletins de ocorrência, apólices).
- **Principais Componentes:**
  - `Attachment`: Metadados do arquivo vinculado a qualquer modelo via `GenericForeignKey`.
  - Validação estrita de extensão, tamanho máximo (10 MB por padrão) e verificação de tipo MIME.
  - Download autenticado via streaming controlado com permissão por tenant (sem acesso direto por `/media/`).

---

## 12. `reports` — Relatórios Operacionais e Exportações

- **Responsabilidade:** Geração assíncrona de relatórios em formatos abertos (CSV) e documentos paginados (PDF).
- **Principais Componentes:**
  - `ReportJob`: Registro de solicitação de relatório com status (`PENDING`, `PROCESSING`, `COMPLETED`, `FAILED`).
  - Geração via Celery com engine ReportLab para PDFs estruturados e `csv.writer` para planilhas.
  - `cleanup_expired_reports_task`: Expiração e deleção segura de relatórios antigos no storage.

---

## 13. `notifications` — Notificações Internas do Sistema

- **Responsabilidade:** Comunicação assíncrona com o usuário sobre eventos críticos.
- **Principais Componentes:**
  - `Notification`: Alertas categorizados (`SYSTEM`, `RENEWAL`, `CLAIM`, `PROPOSAL`, `AI`, `COMMISSION`).
  - Contador dinâmico de notificações não lidas no topbar do sistema.

---

## 14. `ai` — Inteligência Artificial Generativa e Chat

- **Responsabilidade:** Recursos cognitivos, sumarização automática e assistência conversacional.
- **Principais Componentes:**
  - `AISummary`: Resumos estruturados assíncronos gerados por LLM (`gpt-5.5-mini`) para clientes, apólices e sinistros.
  - `AIConversation` e `AIMessage`: Histórico de mensagens persistido por sessão e tenant.
  - Orquestrador LangGraph com ferramentas determinísticas conectadas aos serviços do sistema.
  - Streaming seguro via HTTP (`StreamingHttpResponse`) com sanitização de Markdown.
  - `AIAuditLog`: Trilha de auditoria completa de chamadas de LLM e ferramentas com medição de latência em milissegundos.
