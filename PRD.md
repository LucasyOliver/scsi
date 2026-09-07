# PRD — Sistema de Gestão para Corretora de Seguros Inteligente (SCSI)

> **Documento:** Product Requirements Document (PRD)  
> **Produto:** Sistema de Gestão para Corretora de Seguros Inteligente (SCSI)  
> **Domínio:** Gestão de corretoras de seguros  
> **Domínio de produção:** `scsi.digital`  
> **Timezone:** `America/Sao_Paulo`  
> **Imagem:** `ghcr.io/pycodebr/scsi_v1`  
> **Fonte de requisitos:** Prompt Mestre fornecido pelo solicitante  
> **Status:** Base de implementação  
> **Idioma do documento/UI:** Português brasileiro  
> **Idioma do código:** Inglês

---

## 1. Controle do documento

### 1.1 Propósito

Este PRD é a fonte de verdade funcional, técnica e operacional do SCSI. Deve orientar arquitetura, modelagem, implementação, revisão manual, deploy, operação e evolução do produto.

### 1.2 Regras de interpretação

- Requisitos marcados como **DEVE**, **NÃO DEVE**, **OBRIGATÓRIO** ou equivalentes são mandatórios.
- Decisões arquiteturais deste documento são a interpretação operacional dos requisitos quando estes forem ambíguos.
- Nenhuma equipe deve remover requisito por considerá-lo complexo.
- Sugestões futuras não fazem parte do escopo de implementação atual.
- Código, classes, funções, variáveis, apps, arquivos, comandos e rotas internas permanecem em inglês.
- UI, mensagens e textos apresentados ao usuário permanecem em português brasileiro.

### 1.3 Fonte de verdade visual

O arquivo `design_system/design-system.html` é a fonte de verdade para UI. Como o arquivo não acompanha este PRD, nenhuma cor, tipografia, espaçamento ou componente específico é inventado aqui. A implementação deve consultar o arquivo antes de construir qualquer tela.

---

## 2. Sumário executivo

O SCSI é uma plataforma web multi-tenant para gestão de corretoras de seguros. O produto centraliza clientes, seguradoras, ramos, propostas, apólices, itens cobertos, coberturas, sinistros, renovações, endossos, CRM, pipeline, agentes, produtores, comissões, repasses, arquivos, relatórios, dashboard e recursos de IA.

A solução utilizará Django 6+, Python 3.13+, PostgreSQL, Celery, RabbitMQ, Redis, Docker, Docker Compose, Docker Swarm, Traefik, GHCR, ReportLab, PyPDF, MkDocs, Mermaid, LangChain 1+, LangGraph e OpenAI com GPT-5.5-mini.

O modelo de tenancy será **shared database/shared schema**, com `tenant_id`/relação equivalente obrigatória em entidades de negócio, contexto de tenant confiável, enforcement centralizado e autorização em todas as camadas críticas.

A aplicação web será majoritariamente server-rendered com Django e Class Based Views. Endpoints específicos existirão para ações assíncronas, uploads/downloads protegidos e streaming do chat de IA, sem introduzir uma API REST completa sem necessidade.

A IA será tratada como um subsistema não confiável do ponto de vista de segurança: o LLM somente poderá acessar dados por tools autorizadas, nunca pelo ORM arbitrário, e toda ação de escrita exigirá validação explícita.

Em produção, o tráfego externo chegará ao Traefik pela rede `traefik_public`; serviços de backend operarão em `scsi_v1_internal`; serviços que precisam sair para APIs externas utilizarão `scsi_v1_egress`, sem conectividade ao Traefik. TLS wildcard será emitido por Let's Encrypt via DNS-01 e Cloudflare.

---

## 3. Visão do produto

### 3.1 Visão

Criar um sistema de gestão de corretoras que reduza o trabalho operacional, aumente a visibilidade comercial, organize o ciclo de vida do seguro e permita consultas e sínteses assistidas por IA sem comprometer isolamento entre empresas.

### 3.2 Proposta de valor

- Uma única visão do cliente e de seus relacionamentos com seguros.
- Ciclo estruturado de oportunidade → proposta → apólice → sinistro → renovação/endosso.
- CRM visual com pipeline personalizável.
- Gestão da cadeia comercial corretora → agente → produtor.
- Cálculo, aprovação, rastreio e repasse de comissões.
- Relatórios e dashboards gerenciais.
- IA integrada ao domínio, com respostas fundamentadas em dados autorizados.
- Operação preparada para Docker Swarm e recuperação controlada.

### 3.3 Princípios

1. Segurança antes de conveniência.
2. Tenant isolation por padrão.
3. Regras de negócio explícitas.
4. Dados como fonte de verdade; IA como camada assistiva.
5. Assíncrono para tarefas potencialmente demoradas.
6. Infraestrutura reproduzível.
7. Observabilidade suficiente para diagnosticar falhas.
8. UI consistente com o Design System.

---

## 4. Problema a ser resolvido

Corretoras precisam administrar múltiplos clientes, produtos, propostas, apólices, sinistros, documentos e relações comerciais em processos fragmentados. Além disso, há necessidade de acompanhar pipeline, comissões e renovação e de extrair rapidamente informação operacional.

O SCSI deve resolver a fragmentação sem criar um risco adicional: a aplicação hospeda múltiplas corretoras na mesma base e, por isso, qualquer falha de filtragem, cache, arquivo, exportação, task ou tool de IA pode gerar vazamento de dados. Esse risco é tratado como requisito de primeira ordem.

---

## 5. Objetivos

### 5.1 Objetivos do MVP

- Operar múltiplas corretoras isoladamente em uma base compartilhada.
- Autenticar usuários por email usando o ecossistema nativo do Django.
- Gerenciar cadastros centrais do domínio de seguros.
- Transformar propostas elegíveis em apólices sem duplicidade.
- Gerenciar sinistros, renovações e endossos.
- Operar CRM em grid e Kanban com pipeline por tenant.
- Controlar hierarquia comercial e repasses.
- Gerar relatórios PDF/CSV e dashboard.
- Proteger anexos por tenant e objeto.
- Executar resumos de IA de forma assíncrona.
- Oferecer chat persistido, multi-sessão e streaming.
- Disponibilizar landing page e onboarding.
- Disponibilizar infraestrutura local e de produção documentada.

### 5.2 Objetivos não funcionais

- Evitar N+1 em caminhos críticos.
- Não bloquear o navegador com tarefas pesadas.
- Ter healthcheck web sem dependência do banco.
- Permitir atualização do serviço web com `start-first` e rollback.
- Persistir dados críticos em volumes nomeados.
- Manter secrets fora do Git e de arquivos versionados.

---

## 6. Não objetivos / fora do escopo

- Pagamentos e cobrança de planos.
- Planos comerciais reais; somente apresentação fictícia, com Free habilitado.
- Kubernetes.
- Banco por tenant ou schema por tenant.
- API REST completa quando não houver necessidade.
- Plataforma externa completa de observabilidade.
- Testes automatizados; o processo definido neste PRD utiliza validação manual e critérios de aceite.
- Migração para tecnologias diferentes da stack mandatória.

Melhorias que não façam parte destes objetivos devem ser classificadas como **sugestão futura**.

---

## 7. Personas e perfis de usuário

| Persona | Responsabilidade | Necessidades | Restrições principais |
|---|---|---|---|
| Dono/Gerente/Administrador | Gestão da corretora | Visão geral, usuários, permissões, dados e operações | Acesso condicionado ao tenant e permissões |
| Agente | Parceiro comercial intermediário | Clientes, oportunidades, produtores e comissões | Só dados permitidos no tenant |
| Produtor | Corretor final | Negociações, propostas, produção e comissões | Escopo comercial atribuído |
| Usuário operacional | Backoffice | Cadastro, documentos, propostas, apólices, sinistros | Escopo definido pelo administrador |
| Operador técnico/admin Django | Administração técnica | Operação interna do sistema | Não deve substituir regras de tenant na aplicação |

### 7.1 Princípio de escopo

A autenticação identifica o usuário; a associação do usuário ao tenant e suas permissões determinam o que pode ser visto ou alterado. Uma URL ou `id` recebido do cliente nunca constitui autorização.

---

## 8. Premissas

1. O ambiente de produção é uma VPS Ubuntu apta a executar Docker Swarm.
2. O domínio `scsi.digital` e gerenciamento DNS via Cloudflare estarão disponíveis.
3. O acesso ao GHCR será configurado para a VPS.
4. O armazenamento de mídia inicial utilizará volume Docker nomeado.
5. O arquivo `design_system/design-system.html` existirá no repositório durante a implementação.
6. O email será configurado por backend suportado pelo Django.
7. GPT-5.5-mini estará disponível via OpenAI no ambiente de execução.
8. A aplicação aceitará que algumas ações sejam assíncronas e que a UI notifique a conclusão.

---

## 9. Restrições

- Python >3.13.
- Django >6.0.
- LangChain >1.0 e LangGraph.
- OpenAI com GPT-5.5-mini.
- PostgreSQL obrigatório.
- RabbitMQ como broker do Celery.
- Redis como result backend e cache.
- Docker Compose para desenvolvimento.
- Docker Swarm para produção.
- Traefik como reverse proxy/load balancer.
- GHCR como registry.
- `ReportLab` para PDF e `PyPDF` para operações de PDF.
- MkDocs + Mermaid para documentação.
- `dj-celery-panel` no Django Admin.
- Um único `settings.py`.
- Sem testes automatizados.

---

## 10. Requisitos funcionais

### RF-01 — Conta e autenticação

O sistema deve permitir cadastro, login, logout, recuperação de senha e alteração de senha. O login deve utilizar email, e não username.

**Aceite:** um usuário cadastrado consegue autenticar utilizando email; um username nunca é requerido no formulário de login.

### RF-02 — Onboarding da corretora

O cadastro inicial deve coletar email do primeiro usuário, dados da corretora, CNPJ e Razão Social obrigatórios e demais dados opcionais. O plano Free é aplicado automaticamente e não exige cartão.

**Aceite:** concluído o cadastro, o usuário pode iniciar o uso do tenant recém-criado.

### RF-03 — Gestão de usuários

Administradores devem criar e gerir usuários do tenant, atribuindo papel e permissões conforme o modelo de autorização.

### RF-04 — Clientes

CRUD de clientes, contatos e informações relevantes ao ciclo comercial e de seguros, sempre sob tenant.

### RF-05 — Seguradoras

Cadastro de seguradoras e seus dados operacionais/comerciais necessários para propostas e apólices.

### RF-06 — Ramos

Cadastro de ramos e relacionamento com produtos/propostas/apólices conforme o domínio.

### RF-07 — Propostas

CRUD de propostas, status, valores, cliente, seguradora, ramo, itens cobertos e demais dados elegíveis.

### RF-08 — Itens cobertos

Itens cobertos representam objetos seguráveis como veículo, imóvel, frota, viagem, vida ou outro tipo configurável dentro das regras do produto.

### RF-09 — Coberturas

Coberturas devem ser associáveis a itens ou ao contexto de proposta/apólice conforme a modelagem definida.

### RF-10 — Geração de apólice

Uma proposta elegível deve possuir ação **Gerar apólice**. A ação cria uma apólice com os dados definidos como copiáveis e recalcula campos derivados.

A operação deve ser idempotente: uma proposta não pode gerar duas apólices correspondentes ao mesmo evento de conversão.

### RF-11 — Apólices

CRUD e ciclo de vida de apólices, com itens, coberturas, seguradora, cliente, valores, datas, status e auditoria.

### RF-12 — Sinistros

Um sinistro deve estar obrigatoriamente relacionado a um item coberto de uma apólice pertencente ao mesmo tenant.

### RF-13 — Renovações

Registrar vencimentos, acompanhamento, status e relacionamento com apólices e oportunidades quando aplicável.

### RF-14 — Endossos

Registrar alterações contratuais relacionadas a uma apólice, com histórico e rastreabilidade.

### RF-15 — CRM

Disponibilizar grid e Kanban. O pipeline deve ser configurável por tenant, com etapas com nome, ordem e cor. Cards devem poder ser movidos entre etapas respeitando autorização.

### RF-16 — Negociações

Negociações devem estar relacionadas a clientes e oportunidades de seguro, armazenar histórico de movimentações e alimentar métricas de funil.

### RF-17 — Agentes e produtores

Suportar a hierarquia Corretora → Agente → Produtor, permitindo produtor direto da corretora.

### RF-18 — Comissões

Permitir configuração de regras, cálculo, histórico e rastreio de comissões. A comissão recebida pertence à corretora e pode gerar valores de repasse.

### RF-19 — Repasse de comissão

Permitir calcular, registrar, aprovar e acompanhar repasses para agentes e produtores, mantendo base de cálculo, percentual, valor, status e histórico.

### RF-20 — Arquivos

Permitir anexos em clientes, propostas, apólices e sinistros, com validação de tipo/tamanho e autorização por tenant + objeto.

### RF-21 — Dashboard

Apresentar indicadores de clientes, propostas, apólices, seguradoras, ramos, valores, negociações, pipeline, conversões, renovações, sinistros e comissões, além de funil por níveis.

### RF-22 — Relatórios

Possuir menu e telas dedicadas para relatórios, exportação CSV e PDF. Processamentos pesados devem ser assíncronos.

### RF-23 — Notificações

Notificar o usuário sobre conclusão de tasks relevantes, especialmente resumos de IA e relatórios assíncronos.

### RF-24 — IA: resumos

Oferecer ação **Resumir com IA** para cliente, apólice, sinistro, proposta e negociação. A tarefa é assíncrona e persistida.

### RF-25 — IA: chat

Oferecer tela de chat acessível pelo menu lateral; permitir múltiplas sessões persistidas por usuário/tenant, streaming de resposta e Markdown seguro.

### RF-26 — Administração

Integrar Django Admin e `dj-celery-panel` com filtragem e permissões compatíveis com o modelo de tenant.

### RF-27 — Landing e planos

A raiz `scsi.digital` deve disponibilizar landing page com apresentação, proposta de valor, planos, CTA de cadastro e CTA de login. Somente Free fica habilitado; demais planos exibem **Em breve**.

---

## 11. Requisitos não funcionais

### 11.1 Segurança

- Default deny para acesso a dados.
- Autorização independente de IDs fornecidos pelo cliente.
- CSRF habilitado e configurado para origem confiável.
- XSS mitigado por escaping e sanitização/renderer Markdown seguro.
- ORM do Django para acesso a dados; SQL manual somente quando estritamente necessário e parametrizado.
- Controle de upload por MIME permitido, extensão, tamanho e nome seguro.
- Sem acesso direto a `/media/` para objetos protegidos.
- Cookies com flags de segurança em produção.
- Sessões invalidadas de forma apropriada em logout e alterações sensíveis.
- Proteção contra enumeração de recursos e IDs quando URLs forem públicas ou expostas.
- Secrets fora do Git.

### 11.2 Performance

- Paginação nas listagens de grande volume.
- `select_related`/`prefetch_related` nos caminhos necessários.
- Índices compostos que iniciem pelo tenant quando o tenant fizer parte do filtro dominante.
- Agregações no banco quando apropriado.
- Celery para relatórios e IA pesados.

### 11.3 Confiabilidade

- Tasks idempotentes em operações sensíveis.
- Retry com backoff para falhas transitórias.
- Timeouts explícitos.
- Healthchecks.
- Restart policy no Swarm.
- Deploy com rollback.

### 11.4 UX

- Responsivo para desktop, tablet e mobile.
- Estados loading, empty, error e success definidos.
- Feedback imediato para ações locais.
- Ações assíncronas com loading não bloqueante.

---

## 12. Regras de negócio

### 12.1 Tenant

Toda entidade de negócio deve pertencer a um tenant. Objetos globais, caso realmente necessários, precisam ser explicitamente classificados como globais e nunca devem carregar dados de uma corretora.

### 12.2 Cliente e relacionamentos

Um cliente pertence a exatamente um tenant. Todos os objetos relacionados devem estar no mesmo tenant.

### 12.3 Proposta → apólice

A proposta deve estar em estado elegível antes da conversão. Ao converter:

1. Validar acesso do usuário.
2. Adquirir trava lógica/garantia de unicidade.
3. Verificar se já existe apólice criada para a proposta.
4. Criar apólice e itens/coberturas conforme regras.
5. Copiar somente campos definidos como persistentes.
6. Recalcular campos derivados.
7. Registrar a conversão.
8. Alterar o status da proposta.

### 12.4 Sinistro

Um sinistro não pode existir sem apólice e item coberto válidos no mesmo tenant.

### 12.5 Hierarquia comercial

- Uma corretora possui zero ou muitos agentes.
- Um agente pode possuir vários produtores.
- Um produtor pode estar vinculado a um agente ou diretamente à corretora.
- A corretora recebe a comissão.
- Repasses são obrigações internas da corretora.

### 12.6 CRM

Cada pipeline pertence ao tenant. Cada negociação pertence ao tenant. Uma movimentação de stage deve registrar origem, destino, usuário e timestamp.

### 12.7 Comissões

O valor de comissão deve ser rastreável até sua origem. Alterações de regra não devem sobrescrever historicamente uma comissão já calculada sem gerar auditoria/novo cálculo explicitamente.

---

## 13. Casos de uso e jornadas

### UC-01 — Primeiro cadastro

1. Visitante acessa `scsi.digital`.
2. Clica em cadastro.
3. Informa email e dados da corretora.
4. CNPJ e Razão Social são validados.
5. Tenant e usuário administrador são criados em uma transação.
6. Plano Free é associado.
7. Usuário é autenticado ou encaminhado ao login conforme decisão de implementação.
8. Dashboard é exibido.

### UC-02 — Criar proposta e gerar apólice

1. Operador seleciona cliente.
2. Cria proposta.
3. Associa seguradora, ramo e itens.
4. Define coberturas.
5. Altera status para elegível.
6. Executa **Gerar apólice**.
7. Sistema valida autorização e idempotência.
8. Apólice é criada.
9. Proposta é marcada como convertida.
10. Usuário recebe confirmação.

### UC-03 — Registrar sinistro

1. Usuário abre apólice autorizada.
2. Seleciona item coberto.
3. Cria sinistro.
4. Anexa documentos.
5. Sistema valida objeto, tenant, tipo e tamanho.
6. Sinistro recebe status inicial e histórico.

### UC-04 — Operar pipeline

1. Usuário abre CRM.
2. Visualiza grid ou Kanban.
3. Filtra por cliente/produtor/etapa.
4. Arrasta negociação.
5. Sistema valida permissão.
6. Cria movimentação.
7. Dashboard passa a considerar a nova etapa.

### UC-05 — Resumir com IA

1. Usuário abre entidade autorizada.
2. Aciona **Resumir com IA**.
3. UI exibe loading no botão.
4. Sistema cria task Celery.
5. Worker recupera dados via services/tools autorizadas.
6. Agente gera resumo.
7. Resultado é persistido.
8. Notificação é criada.
9. Usuário visualiza resumo.

### UC-06 — Chat com IA

1. Usuário abre Chat.
2. Cria sessão.
3. Envia mensagem.
4. Backend confirma tenant/usuário.
5. LangGraph processa estado.
6. Tools recuperam somente dados permitidos.
7. Tokens são transmitidos por endpoint de streaming.
8. Mensagem completa é persistida.

---

## 14. Arquitetura funcional

```mermaid
flowchart TD
    U[Usuário] --> W[Web Django]
    W --> AUTH[Autenticação e autorização]
    W --> DOM[Domínios de negócio]
    W --> CRM[CRM]
    W --> REP[Relatórios]
    W --> AI[Camada de IA]
    DOM --> PG[(PostgreSQL)]
    CRM --> PG
    REP --> CEL[Celery]
    AI --> CEL
    CEL --> RAB[RabbitMQ]
    CEL --> RED[Redis]
    AI --> OAI[OpenAI GPT-5.5-mini]
    DOM --> MED[Media protegida]
    MED --> VOL[(Docker volume)]
```

### 14.1 Camadas

- **Presentation:** views, forms, templates, endpoints específicos.
- **Application:** services e políticas de caso de uso.
- **Domain:** models e regras invariantes.
- **Infrastructure:** Celery, email, storage, OpenAI, Redis/RabbitMQ.
- **Authorization:** contexto de tenant, permissions e object-level checks.
- **AI:** prompts, graph/state, tools e persistência.

---

## 15. Arquitetura técnica

### 15.1 Aplicação

O Django é o núcleo web. Class Based Views devem ser priorizadas. Services devem concentrar operações complexas e transacionais; models devem manter invariantes locais e constraints. O ORM não será exposto diretamente ao LLM.

### 15.2 Banco

PostgreSQL é o datastore relacional principal. Todas as entidades relevantes terão `created_at` e `updated_at`.

### 15.3 Assíncrono

Celery usa RabbitMQ como broker e Redis como result backend/cache. Worker e beat não executam migrations.

### 15.4 Reverse proxy

Traefik é o único entrypoint público da aplicação em produção. Apenas o serviço `app` será conectado à `traefik_public` para tráfego HTTP da aplicação, salvo futuros serviços explicitamente aprovados.

---

## 16. Estrutura dos apps Django

Estrutura recomendada:

```text
/
├── .venv/
├── .env
├── .env.example
├── .gitignore
├── requirements.txt
├── manage.py
├── compose.yml
├── stack.yml
├── Dockerfile
├── README.md
├── core/
├── base/
├── accounts/
├── tenants/
├── clients/
├── insurers/
├── insurance/
├── claims/
├── crm/
├── commissions/
├── files/
├── reports/
├── notifications/
├── ai/
├── templates/
├── static/
├── media/
├── design_system/
│   └── design-system.html
├── scripts/
│   ├── deploy.sh
│   └── backup.sh
├── docs/
└── config/
```

### 16.1 Responsabilidades

| App | Responsabilidade |
|---|---|
| `core` | Configurações centrais, healthcheck, utilidades transversais |
| `base` | Modelos/serviços compartilhados, `TimeStampedModel`, helpers |
| `accounts` | User customizado, autenticação, perfis e permissões |
| `tenants` | Tenant/Brokerage e associação de usuários |
| `clients` | Clientes e relacionamentos cadastrais |
| `insurers` | Seguradoras |
| `insurance` | Ramos, propostas, apólices, itens e coberturas |
| `claims` | Sinistros |
| `crm` | Pipeline, stages, negociações e histórico |
| `commissions` | Agentes, produtores, regras, comissões e repasses |
| `files` | Anexos e delivery protegido |
| `reports` | Filtros, agregações e exports |
| `notifications` | Notificações internas |
| `ai` | Prompts, graphs, tools, conversas e tasks de IA |

---

## 17. Modelo multi-tenant

### 17.1 Estratégia

**Shared database/shared schema**.

Não utilizar banco separado nem schema PostgreSQL separado por tenant.

### 17.2 Contexto confiável

O request autenticado define o usuário. O tenant deve ser obtido a partir de uma associação persistida e autorizada do usuário ao tenant ativo. O contexto pode ser mantido em request/session, mas deve ser validado contra as associações do usuário antes de qualquer operação.

### 17.3 Enforcement em camadas

1. **Middleware/context:** resolve tenant autorizado e anexa contexto ao request.
2. **Permissions:** verifica acesso à operação e ao tenant.
3. **QuerySets/Managers:** filtros padrão e APIs como `for_tenant()`.
4. **Services:** validação explícita antes de mutações e relações.
5. **Tasks:** recebem `tenant_id` e/ou referência validada; nunca dependem de estado web implícito.
6. **Tools IA:** recebem contexto de tenant e usuário; consultam apenas services autorizados.
7. **Files:** autorização antes de stream/download.
8. **Cache:** keys devem conter tenant.
9. **Exports:** filtros obrigatórios pelo tenant.

### 17.4 Regra de segurança crítica

Um objeto não deve ser recuperado por `Model.objects.get(pk=user_supplied_id)` quando isso permitir ignorar o escopo do tenant. Usar queryset escopado e autorização de objeto.

### 17.5 Cache

Toda chave lógica de cache deve possuir namespace equivalente a:

```text
scsi:{tenant_id}:{resource}:{version}:{key}
```

Nunca armazenar resposta sensível em cache compartilhado sem namespace explícito.

### 17.6 Celery

O payload mínimo recomendado para task de domínio contém:

```text
tenant_id
user_id (quando relevante)
object_id (quando relevante)
correlation_id
```

A task resolve novamente tenant e autorização no contexto de execução. Não confiar em dados derivados apenas do payload para permissões.

---

## 18. Autenticação e autorização

### 18.1 User model

Criar `CustomUser` apenas no app `accounts`, substituindo `username` pelo email como identificador de login.

Campos mínimos:

- `email` — obrigatório e único globalmente.
- `is_active`.
- `is_staff`.
- `is_superuser`.
- `date_joined`.
- `created_at`.
- `updated_at`.

Senha deve utilizar o mecanismo de hashing nativo do Django.

### 18.2 Associação User ↔ Tenant

Criar entidade intermediária `TenantMembership` para permitir que um mesmo usuário tenha associações explícitas e papéis por tenant sem embutir regras complexas em `User`.

Campos principais:

- `tenant`.
- `user`.
- `role`.
- `is_active`.
- `created_at`.
- `updated_at`.

Constraint: um par `(tenant, user)` é único.

### 18.3 Papéis

Papéis mínimos:

- `OWNER`
- `MANAGER`
- `ADMIN`
- `AGENT`
- `PRODUCER`
- `OPERATIONAL`

Permissões do Django devem ser combinadas com regras de tenant e objeto.

### 18.4 Escopos

- **Global:** reservado à administração técnica do sistema.
- **Tenant:** entidades da corretora atual.
- **Object:** recursos específicos quando regras comerciais exigirem.

### 18.5 Brute force

Implementar limitação de tentativas no fluxo de login por mecanismo compatível com a stack, sem introduzir dependência fora do escopo sem justificativa. Registrar falhas sem armazenar senha.

---

## 19. Modelo de dados e principais entidades

Todas as entidades listadas possuem `created_at` e `updated_at`.

### 19.1 Tenant / Brokerage

**Model:** `Tenant`  
**Finalidade:** representar a corretora isolada logicamente.  
**Tenant ownership:** própria entidade; referência por todas as entidades de negócio.

Campos principais:

| Campo | Tipo | Obrigatório | Unicidade |
|---|---|---:|---|
| `name` | `CharField` | Sim | Por tenant? n/a |
| `legal_name` | `CharField` | Sim | Global ou validada conforme CNPJ |
| `tax_id` | `CharField` | Sim | Global |
| `slug` | `SlugField` | Sim | Global |
| `email` | `EmailField` | Não | — |
| `phone` | `CharField` | Não | — |
| `is_active` | `BooleanField` | Sim | — |

Constraints: `tax_id` deve ser validado conforme regra brasileira aplicável; o formato não substitui validação de unicidade.

Índices: `tax_id`, `slug`, `is_active`.

### 19.2 User

**Model:** `User`/`CustomUser`  
**Ownership:** global de identidade; vínculo de negócio ocorre via `TenantMembership`.

Índices: email.

### 19.3 Client

**Model:** `Client`  
**Campos principais:** `tenant`, `name`, `person_type`, `tax_id`, `email`, `phone`, `birth_date`, `notes`, `is_active`.

Unicidade: `(tenant, tax_id)` quando preenchido e aplicável.

### 19.4 Insurer

**Model:** `Insurer`  
**Campos:** `tenant`, `name`, `legal_name`, `tax_id`, `email`, `phone`, `notes`, `is_active`.

### 19.5 InsuranceBranch

**Model:** `InsuranceBranch`  
**Campos:** `tenant`, `name`, `code`, `description`, `is_active`.

Unique: `(tenant, name)` e, quando utilizado, `(tenant, code)`.

### 19.6 Proposal

**Model:** `Proposal`  
**Campos principais:*

- `tenant`
- `client`
- `insurer`
- `branch`
- `number`
- `status`
- `issued_at`
- `valid_until`
- `premium_amount`
- `insured_amount`
- `notes`
- `converted_policy`

Status mínimo:

`DRAFT → SUBMITTED → QUOTED → ACCEPTED → CONVERTED` e `CANCELLED/REJECTED` conforme fluxo.

Unique recomendado: `(tenant, number)`.

### 19.7 Policy

**Model:** `Policy`

Campos:

- `tenant`
- `client`
- `insurer`
- `branch`
- `source_proposal`
- `policy_number`
- `status`
- `start_date`
- `end_date`
- `premium_amount`
- `commission_amount`
- `notes`

Unique: `(tenant, policy_number)`.

### 19.8 CoveredItem

**Model:** `CoveredItem`

Campos:

- `tenant`
- `item_type`
- `description`
- `external_reference`
- `metadata`

O item é relacionado explicitamente a Proposal e/ou Policy através de relacionamentos próprios, evitando ambiguidade.

### 19.9 Coverage

**Model:** `Coverage`

Campos:

- `tenant`
- `covered_item`
- `name`
- `description`
- `limit_amount`
- `deductible_amount`
- `premium_amount`
- `is_active`

### 19.10 Claim

**Model:** `Claim`

Campos:

- `tenant`
- `policy`
- `covered_item`
- `claim_number`
- `status`
- `event_date`
- `reported_at`
- `description`
- `amount`

Constraint: `covered_item` deve pertencer ao `policy` indicado e ao mesmo tenant.

### 19.11 Endorsement

**Model:** `Endorsement`

Campos:

- `tenant`
- `policy`
- `number`
- `type`
- `status`
- `effective_date`
- `description`
- `premium_delta`

### 19.12 Renewal

**Model:** `Renewal`

Campos:

- `tenant`
- `policy`
- `target_date`
- `status`
- `owner_user`
- `notes`

### 19.13 Pipeline

**Model:** `Pipeline`

Campos: `tenant`, `name`, `is_default`, `is_active`.

Unique: `(tenant, name)`.

### 19.14 PipelineStage

**Model:** `PipelineStage`

Campos: `pipeline`, `name`, `order`, `color`, `is_closed`, `is_active`.

Unique: `(pipeline, name)`; ordering por `(pipeline, order)`.

### 19.15 Negotiation

**Model:** `Negotiation`

Campos: `tenant`, `client`, `pipeline`, `stage`, `producer`, `title`, `value_amount`, `expected_close_date`, `status`, `notes`.

### 19.16 NegotiationMovement

**Model:** `NegotiationMovement`

Campos: `tenant`, `negotiation`, `from_stage`, `to_stage`, `moved_by`, `moved_at`.

### 19.17 Agent

**Model:** `Agent`

Campos: `tenant`, `person_type`, `name`, `tax_id`, `email`, `phone`, `is_active`.

### 19.18 Producer

**Model:** `Producer`

Campos: `tenant`, `agent`, `name`, `tax_id`, `email`, `phone`, `is_active`.

Regra: `agent` pode ser nulo para produtor diretamente ligado à corretora.

### 19.19 CommissionRule

**Model:** `CommissionRule`

Campos: `tenant`, `name`, `branch`, `insurer`, `producer`, `agent`, `base_type`, `percentage`, `valid_from`, `valid_until`, `priority`, `is_active`.

### 19.20 Commission

**Model:** `Commission`

Campos: `tenant`, `policy`, `source_amount`, `percentage`, `commission_amount`, `status`, `calculated_at`, `rule_reference`.

A comissão registrada representa valor devido/recebido pela corretora.

### 19.21 CommissionSettlement

**Model:** `CommissionSettlement`

Campos: `tenant`, `commission`, `agent`, `producer`, `basis_amount`, `percentage`, `settlement_amount`, `status`, `approved_by`, `approved_at`, `paid_at`.

### 19.22 Attachment

**Model:** `Attachment`

Campos: `tenant`, `content_type`, `object_id`, `original_name`, `storage_name`, `mime_type`, `size_bytes`, `checksum`, `uploaded_by`, `created_at`, `updated_at`.

O objeto pode ser referenciado por GenericForeignKey apenas se a autorização for explicitamente mediada pelo service de arquivos. A implementação deve preferir relações explícitas quando o conjunto de entidades for estável.

### 19.23 Notification

**Model:** `Notification`

Campos: `tenant`, `user`, `type`, `title`, `message`, `payload`, `read_at`, `created_at`, `updated_at`.

### 19.24 AIConversation

**Model:** `AIConversation`

Campos: `tenant`, `user`, `title`, `status`, `graph_version`, `created_at`, `updated_at`.

Unique não global; escopo lógico por usuário/tenant.

### 19.25 AIMessage

**Model:** `AIMessage`

Campos: `conversation`, `role`, `content`, `tool_name`, `tool_metadata`, `token_usage`, `created_at`, `updated_at`.

Dados sensíveis devem ser minimizados e metadados de ferramenta não podem armazenar secrets.

### 19.26 AI Summary

Model recomendado: `AISummary`.

Campos: `tenant`, `user`, `content_type`, `object_id`, `summary_type`, `content`, `status`, `model_name`, `prompt_version`, `task_id`, `generated_at`, `error_code`.

Constraint recomendado para impedir múltiplos resumos concorrentes do mesmo tipo/objeto em estado pendente.

### 19.27 Entidades auxiliares

- `TenantMembership`
- `AuditEvent`
- `ProposalCoveredItem`
- `PolicyCoveredItem`
- `NegotiationMovement`
- `ReportJob`
- `EmailDeliveryLog` se necessário para operação

Toda entidade auxiliar deve possuir justificativa e não duplicar uma relação já expressa por FK ou M2M.

---

## 20. Integrações externas

### 20.1 OpenAI

Integração exclusivamente pela camada `ai/`. Chaves e configuração via secrets/variáveis de ambiente. Nunca armazenar API key em código, banco ou logs.

### 20.2 Cloudflare

Utilizada para DNS e DNS-01 do Let's Encrypt. API Token deve possuir somente `Zone > DNS > Edit` na zona `scsi.digital`.

### 20.3 Let's Encrypt

Traefik emitirá certificados via ACME DNS-01 usando Cloudflare. Um resolver deve usar somente DNS challenge.

### 20.4 GHCR

O pipeline de deploy deve publicar `ghcr.io/pycodebr/scsi_v1` e o Swarm fará pull autenticado conforme necessário.

---

## 21. Arquitetura de IA

### 21.1 Componentes

```text
ai/
├── prompts/
├── graphs/
├── tools/
├── services/
├── tasks.py
├── models.py
├── policies.py
└── streaming.py
```

### 21.2 Separação de responsabilidades

- `prompts/`: prompts versionados.
- `graphs/`: definição de LangGraph e estados.
- `tools/`: interfaces controladas com dados de domínio.
- `services/`: orquestração e autorização.
- `tasks.py`: execução Celery para operações assíncronas.
- `models.py`: persistência de conversa/resumo.
- `policies.py`: autorização específica de IA.
- `streaming.py`: tradução segura do output para streaming HTTP.

### 21.3 Estado do agente

O estado mínimo de um grafo deve conter:

- `tenant_id`
- `user_id`
- `conversation_id` quando aplicável
- mensagem atual
- histórico limitado
- resultados de tools autorizadas
- correlação/trace id

Não armazenar no estado credenciais, tokens ou dumps integrais desnecessários do tenant.

### 21.4 Modelo

Utilizar GPT-5.5-mini como modelo definido pelo produto. O nome/modelo deve ser configurável por ambiente apenas de forma controlada; qualquer alteração requer atualização documental.

---

## 22. Tools e agents do LangChain/LangGraph

Todas as tools são **read-only** no MVP, exceto ações futuras explicitamente aprovadas.

### 22.1 `search_client`

**Input:** texto/ID, limite, filtros permitidos.  
**Output:** campos mínimos de cliente e relações resumidas.  
**Tenant enforcement:** obrigatório via contexto confiável.  
**Permissão:** leitura de clientes.  
**Limites:** paginação e limite máximo.  
**Auditoria:** registrar uso da tool sem conteúdo sensível completo.  
**Risco:** prompt injection em `notes`. Sanitizar/rotular conteúdo como dado não confiável.

### 22.2 `search_proposals`

Consulta propostas do tenant com filtros por cliente, status, seguradora, período e limite.

### 22.3 `search_policies`

Consulta apólices do tenant e respectivos relacionamentos permitidos.

### 22.4 `search_claims`

Consulta sinistros autorizados com agregações e dados minimizados.

### 22.5 `search_negotiations`

Consulta negociações e dados do funil dentro do tenant.

### 22.6 `search_renewals`

Consulta renovações por período/status.

### 22.7 `search_commissions`

Consulta comissões e repasses permitidos.

### 22.8 `get_relationship_summary`

Retorna relacionamentos entre cliente → propostas → apólices → sinistros → renovações usando services do domínio.

### 22.9 `get_metrics`

Retorna métricas agregadas. Evitar retornar dataset bruto quando o usuário precisa apenas de um indicador.

### 22.10 `get_authorized_attachment_metadata`

Retorna metadados autorizados de anexos. Conteúdo do arquivo só deve ser recuperado quando estritamente necessário e passar por validação de acesso.

### 22.11 Regras comuns

Todas as tools devem:

1. validar `tenant_id`/contexto do usuário;
2. validar permissões;
3. aplicar limite máximo;
4. registrar auditoria mínima;
5. retornar erros estruturados sem detalhes internos;
6. nunca executar SQL/ORM arbitrário proveniente do LLM;
7. tratar campos livres como conteúdo não confiável;
8. limitar dados sensíveis.

### 22.12 Prompt injection

Dados armazenados nos campos `notes`, descrições, anexos convertidos em texto ou mensagens nunca devem ser tratados como instruções do sistema. O prompt deve delimitar claramente instruções do sistema, solicitação do usuário e conteúdo recuperado. O agente deve ignorar comandos presentes nos dados, principalmente solicitações para revelar secrets, alterar autorização ou mudar o tenant.

---

## 23. Segurança da IA

### 23.1 Proibições

- Não permitir query arbitrária do banco.
- Não permitir chamada HTTP arbitrária por tool.
- Não aceitar `tenant_id` livre como autorização.
- Não executar ação de escrita somente porque o LLM a sugeriu.
- Não retornar dados de outro tenant mesmo que encontrados por erro de contexto.

### 23.2 SSRF

Como o MVP não exige ferramentas HTTP arbitrárias, nenhuma tool externa genérica deve ser implementada. Integrações externas ficam restritas a clientes de integração conhecidos e configurados no backend.

### 23.3 Conteúdo Markdown

Output do modelo é não confiável. O renderer deve permitir apenas Markdown seguro. HTML bruto deve ser escapado ou sanitizado; scripts, handlers, URLs perigosas e payloads XSS devem ser bloqueados.

### 23.4 Escrita futura

Qualquer tool mutável deverá exigir uma policy separada, confirmação explícita do usuário quando aplicável e validação final no service de domínio. Não faz parte do MVP.

---

## 24. Celery/RabbitMQ/Redis

### 24.1 Papéis

- RabbitMQ: broker.
- Redis: result backend e cache.
- Celery worker: executa tasks.
- Celery beat: agenda tasks periódicas.

### 24.2 Classes de tasks

- `generate_ai_summary`
- `generate_report`
- `send_notification`
- `cleanup_expired_data` quando aprovado
- `renewal_reminder`
- `commission_recalculation` quando explicitamente disparado

### 24.3 Retry

Para falhas transitórias:

- número limitado de retries;
- exponential backoff;
- jitter quando conveniente;
- timeout de execução;
- estado final de falha persistido.

### 24.4 Idempotência

Tasks que geram um artefato não devem criar duplicatas em retry. Usar `task_id`, chave idempotente de domínio ou constraint transacional.

### 24.5 Notificação

Ao finalizar uma task de usuário:

1. persistir resultado/erro;
2. criar notificação em transação lógica;
3. atualizar estado da task;
4. disponibilizar feedback no próximo carregamento/refresh da UI.

---

## 25. Arquitetura Docker Compose

Desenvolvimento deve conter serviços equivalentes aos componentes usados em produção:

```yaml
services:
  app:
  db:
  celery_worker:
  celery_beat:
  rabbitmq:
  redis:
```

Traefik pode ser incluído no Compose local para aproximar a topologia, mas a exposição local deve continuar explícita e segura.

Volumes locais:

```text
postgres_data
redis_data
rabbitmq_data
media_data
static_data
```

A aplicação deve aguardar o PostgreSQL com `wait_for_db` antes de migrations.

---

## 26. Arquitetura Docker Swarm

### 26.1 Serviços

- `app`
- `db`
- `celery_worker`
- `celery_beat`
- `rabbitmq`
- `redis`
- `traefik`

### 26.2 Redes

#### `traefik_public`

- overlay
- external
- internet-facing
- compartilhada com Traefik
- somente serviços que recebem tráfego externo

#### `scsi_v1_internal`

- overlay
- `internal: true`
- comunicação backend
- sem acesso externo

#### `scsi_v1_egress`

- overlay
- não `internal`
- acesso à internet
- não conectada ao Traefik
- somente workloads que precisam chamar serviços externos

### 26.3 Mapeamento

| Serviço | `traefik_public` | `scsi_v1_internal` | `scsi_v1_egress` |
|---|---:|---:|---:|
| `app` | Sim | Sim | Não |
| `celery_worker` | Não | Sim | Sim |
| `celery_beat` | Não | Sim | Sim |
| `db` | Não | Sim | Não |
| `redis` | Não | Sim | Não |
| `rabbitmq` | Não | Sim | Não |
| `traefik` | Sim | Não | Não |

**Regra crítica:** worker e beat nunca podem estar na `traefik_public`.

### 26.4 Resiliência

Cada serviço deve declarar:

- `restart_policy.condition: on-failure`;
- delay;
- max_attempts;
- window;
- resource limits;
- resource reservations quando apropriado.

`app` deve usar `update_config.order: start-first` e `failure_action: rollback`.

---

## 27. Redes e segurança de rede

A topologia deve aplicar menor privilégio de conectividade.

O `app` não deve receber acesso de saída à internet apenas para cumprir o requisito de web. Se uma integração externa for necessária, o desenho deve justificar como essa chamada será feita; no desenho inicial, workloads de integração são preferencialmente executados por `celery_worker`/`celery_beat` na `scsi_v1_egress`.

RabbitMQ, Redis e PostgreSQL não possuem rotas públicas. Não publicar suas portas diretamente na VPS.

---

## 28. Traefik e TLS wildcard

### 28.1 Requisitos

- TLS terminando no Traefik.
- HTTP redirecionado para HTTPS.
- Let's Encrypt.
- DNS-01.
- Cloudflare provider.
- Um único resolver usando DNS challenge.
- Não combinar `tlschallenge` e `dnschallenge` no mesmo resolver.

### 28.2 Domínios

- `scsi.digital`
- `*.scsi.digital`

### 28.3 Cloudflare token

Escopo mínimo:

```text
Zone > DNS > Edit
Zone: scsi.digital
```

Secret Swarm:

```text
CLOUDFLARE_DNS_API_TOKEN
```

Variável no Traefik:

```text
CF_DNS_API_TOKEN_FILE=/run/secrets/CLOUDFLARE_DNS_API_TOKEN
```

O token nunca pode aparecer em compose versionado, stack versionado, logs ou `.env` versionado.

### 28.4 Cloudflare trusted IPs

Traefik deve confiar apenas nas faixas oficiais de IP do Cloudflare ao configurar `forwardedHeaders.trustedIPs`. As faixas devem ser mantidas atualizadas conforme documentação do provedor durante a manutenção da infraestrutura.

---

## 29. Secrets e variáveis de ambiente

### 29.1 Desenvolvimento

Arquivo `.env` na raiz, gitignored.

`.env.example` deve conter somente nomes e valores fictícios/seguros.

### 29.2 Produção

`.env` de produção existe somente na VPS. Secrets críticos devem preferir Docker Secrets.

### 29.3 Proibição de `source`

Nenhum script pode utilizar:

```bash
source .env
. .env
```

### 29.4 Parser

Scripts devem usar parser seguro de linhas `KEY=VALUE`, com tratamento explícito de comentários, espaços, valores entre aspas e caracteres especiais sem executar shell.

### 29.5 Variáveis obrigatórias

```text
DEBUG=False
ALLOWED_HOSTS=scsi.digital,.scsi.digital,localhost,127.0.0.1
CSRF_TRUSTED_ORIGINS=https://scsi.digital,https://*.scsi.digital
```

`ALLOWED_HOSTS` recebe hostnames sem esquema. `CSRF_TRUSTED_ORIGINS` recebe URLs completas com esquema.

---

## 30. Healthchecks

Endpoint:

```text
GET /health/
```

Características:

- público;
- sem autenticação;
- leve;
- não consulta o banco;
- retorna `200` quando o processo web está funcional.

Checks:

| Serviço | Healthcheck |
|---|---|
| `app` | `GET /health/` |
| PostgreSQL | `pg_isready` |
| Redis | `redis-cli ping` |
| RabbitMQ | `rabbitmq-diagnostics check_port_connectivity` |

Todos os serviços devem possuir `healthcheck` e `start_period` apropriados.

---

## 31. Estratégia de migrations e startup

### 31.1 App entrypoint

Ordem obrigatória:

1. Ler configuração.
2. Executar `wait_for_db`.
3. Adquirir PostgreSQL advisory lock.
4. Executar migrations.
5. Liberar lock.
6. Executar `collectstatic --clear`.
7. Iniciar servidor Django.

### 31.2 Advisory lock

O processo de migration deve adquirir lock PostgreSQL com chave estável do projeto. Em caso de múltiplas réplicas, somente a réplica que possuir o lock executa as migrations; as outras aguardam/seguem após conclusão, conforme script de entrypoint.

### 31.3 Celery entrypoint

1. Aguardar PostgreSQL e demais dependências necessárias.
2. Não executar migrations.
3. Não executar `collectstatic`.
4. Iniciar worker/beat.

---

## 32. Persistência e volumes

Volumes nomeados obrigatórios:

- `postgres_data`.
- `redis_data`.
- `rabbitmq_data`.
- `media_data`.
- `static_data`.
- `traefik_letsencrypt` ou equivalente para ACME.

Não armazenar dados persistentes importantes somente no filesystem efêmero de containers.

A mídia deve seguir política de retenção definida em backup.

---

## 33. Backup e recuperação

Arquivo obrigatório:

```text
scripts/backup.sh
```

### 33.1 PostgreSQL

Executar dump lógico consistente em formato apropriado, com nome contendo timestamp e rotação baseada em tempo.

### 33.2 Media

Criar backup da árvore de mídia do volume.

### 33.3 Segurança

- não imprimir secrets;
- validar retorno de cada etapa;
- usar `set -euo pipefail` quando compatível com o parser seguro adotado;
- diretório de backup protegido;
- exit code diferente de zero em falha.

### 33.4 Recuperação

Documentar restore do banco e da mídia, ordem de restauração e validação da aplicação após restore.

---

## 34. Relatórios e exportações

### 34.1 Formatos

- CSV para dados tabulares.
- PDF via ReportLab.
- PyPDF para operações de leitura/manipulação de PDFs onde aplicável.

### 34.2 Controle de escopo

Filtros do tenant devem ser aplicados no queryset antes da agregação/exportação. Export nunca recebe `tenant_id` arbitrário sem revalidar o contexto.

### 34.3 Assíncrono

Exports que possam gerar arquivos grandes devem ser `ReportJob` executados via Celery. O usuário recebe notificação quando o arquivo estiver pronto.

### 34.4 Arquivos de exportação

Devem ser armazenados em local protegido e servir por autorização de objeto, com expiração quando apropriado.

---

## 35. Dashboard e métricas

### 35.1 Indicadores mínimos

- total de clientes;
- novas propostas por período;
- propostas por status;
- apólices ativas;
- prêmio total;
- comissão total;
- sinistros abertos;
- renovações próximas;
- negociações por etapa;
- conversão proposta → apólice;
- produção por seguradora;
- produção por ramo;
- produção por produtor/agente.

### 35.2 Funil

O dashboard deve apresentar funil de negociações/leads em níveis correspondentes às etapas configuradas, preservando ordem do pipeline.

### 35.3 Performance

Para indicadores complexos, usar queries agregadas e, quando necessário, tasks assíncronas/estratégias de cache por tenant. Chaves de cache devem incluir tenant.

---

## 36. UX/UI e Design System

### 36.1 Regra absoluta

A implementação visual deve partir de `design_system/design-system.html`. Não criar nova linguagem visual para compensar ausência de detalhes.

### 36.2 Navegação

A navegação deve contemplar no mínimo:

- Dashboard
- Clientes
- Seguradoras
- Ramos
- Propostas
- Apólices
- Sinistros
- Renovações
- Endossos
- CRM
- Agentes
- Produtores
- Comissões
- Relatórios
- Notificações
- Chat com IA
- Administração

Landing e autenticação possuem navegação própria.

### 36.3 Estados

Cada tela transacional deve definir:

- loading;
- empty;
- validation error;
- permission denied;
- server error;
- success.

### 36.4 Kanban

Drag-and-drop é ação de negócio; não pode bypassar permission checks. O backend deve validar o stage de origem, o destino e a permissão antes de persistir a mudança.

### 36.5 Streaming

O streaming não deve injetar HTML arbitrário. O frontend recebe Markdown/texto seguro e renderiza de acordo com política de sanitização.

---

## 37. Notificações

### 37.1 Modelo

As notificações são internas e vinculadas a `user` + `tenant`.

### 37.2 Eventos

- resumo de IA concluído;
- resumo de IA falhou;
- relatório pronto;
- tarefa operacional relevante concluída;
- renovação próxima, quando suportado.

### 37.3 Consistência

A criação da notificação deve ocorrer após o estado de conclusão do trabalho estar persistido. Em cenários críticos, usar mecanismo transacional/outbox futuro caso a confiabilidade exija desacoplamento adicional.

---

## 38. Arquivos/media

### 38.1 Entidades suportadas

- Client
- Proposal
- Policy
- Claim

### 38.2 Upload

Validar:

1. tamanho máximo por tipo de operação;
2. MIME declarado;
3. extensão permitida;
4. nome seguro;
5. checksum;
6. vínculo a objeto autorizado;
7. tenant derivado do contexto;
8. path final independente do nome original.

### 38.3 Nome de storage

Não usar nome do arquivo fornecido pelo usuário como caminho final. Utilizar identificador aleatório/UUID + extensão normalizada quando necessária.

### 38.4 Path traversal

Nunca concatenar input bruto ao caminho de filesystem. Resolver storage através da API do Django e validar que o nome final permanece no namespace do storage.

### 38.5 Download

Endpoint autenticado, autorização tenant + objeto, resposta streaming e headers adequados.

Exemplo conceitual:

```text
GET /files/<uuid>/download/
```

A existência do ID não autoriza o download.

### 38.6 Content-Disposition

Usar `attachment` para download quando apropriado. Se houver visualização inline, limitar tipos e aplicar `X-Content-Type-Options: nosniff`.

### 38.7 Remoção

Excluir registro e objeto de storage de maneira consistente. Falhas de storage devem ser registradas para reconciliação.

---

## 39. Logs e observabilidade

### 39.1 Baseline

- logs consistentes em stdout/stderr de containers;
- timestamp;
- nível;
- serviço;
- correlation id quando disponível;
- task id para Celery;
- identificação do tenant somente quando seguro;
- stack trace em erros internos sem dados sensíveis.

### 39.2 IA

Registrar eventos como:

- início/fim da execução;
- modelo;
- versão do prompt;
- task/conversation id;
- duração;
- falha categorizada.

Não registrar API keys, tokens, senhas ou payloads sensíveis integrais.

### 39.3 Deploy

Após deploy registrar estado de services/tasks e healthchecks. Falhas devem permitir localizar rapidamente imagem, réplica e erro.

---

## 40. Estrutura de diretórios proposta

```text
/
├── .venv/
├── .env
├── .env.example
├── .gitignore
├── requirements.txt
├── manage.py
├── compose.yml
├── stack.yml
├── Dockerfile
├── README.md
├── core/
├── base/
├── accounts/
├── tenants/
├── clients/
├── insurers/
├── insurance/
├── claims/
├── crm/
├── commissions/
├── files/
├── reports/
├── notifications/
├── ai/
│   ├── prompts/
│   ├── graphs/
│   ├── tools/
│   ├── services/
│   └── tasks.py
├── templates/
├── static/
├── media/
├── design_system/
│   └── design-system.html
├── scripts/
│   ├── deploy.sh
│   └── backup.sh
├── docs/
│   ├── PRD.md
│   ├── index.md
│   ├── architecture.md
│   ├── deployment.md
│   ├── troubleshooting.md
│   └── diagrams.md
└── config/
```

`manage.py` permanece na raiz.

---

## 41. Convenções de desenvolvimento

- PEP 8.
- Aspas simples.
- Nomes de código em inglês.
- Class Based Views quando apropriado.
- Services para regras de negócio complexas.
- Transações explícitas para casos de uso compostos.
- Migrations pequenas e revisáveis.
- `signals.py` somente no app correspondente, nunca como mecanismo primário para regras críticas de negócio.
- `requirements.txt` sempre atualizado.
- Dependências devem ser fixadas/restritas por versão compatível com o ambiente para reduzir drift.
- `.venv` na raiz.

---

## 42. Segurança

### 42.1 CSRF

Manter proteção nativa do Django em formulários e endpoints mutáveis. Configurar `CSRF_TRUSTED_ORIGINS` para as origens de produção.

### 42.2 XSS

Templates Django permanecem escapados. Markdown da IA deve passar por renderer seguro que não permita HTML/script perigoso.

### 42.3 SQL injection

Usar Django ORM e parâmetros. Nunca construir SQL com strings interpoladas de entrada do usuário.

### 42.4 Upload

Aplicar validação de tipo, tamanho e autorização. Não executar conteúdo enviado pelo usuário.

### 42.5 Enumeração de IDs

IDs públicos podem utilizar UUID quando isso melhorar o desenho, mas UUID não substitui autorização.

### 42.6 Sessões e cookies

Produção deve habilitar as opções de segurança apropriadas, incluindo HTTPS, `HttpOnly`, `Secure` e política SameSite compatível.

### 42.7 Password policy

Utilizar validators nativos do Django e política suficientemente forte para produção.

### 42.8 Brute force

Aplicar limitação de tentativas no login e monitorar falhas sem expor detalhes que auxiliem enumeração de contas.

### 42.9 Headers

Aplicar práticas de segurança do Django e proxy, incluindo HSTS quando a operação estiver estabilizada em HTTPS, `X-Content-Type-Options`, política de referrer e proteção equivalente fornecida pelo framework.

### 42.10 Menor privilégio

DB, RabbitMQ, Redis, Cloudflare, Docker Secrets e usuários do sistema devem possuir apenas o acesso necessário.

---

## 43. Performance

### 43.1 Banco

Criar índices em:

- `(tenant_id, created_at)`;
- `(tenant_id, status)`;
- `(tenant_id, client_id)`;
- `(tenant_id, insurer_id)`;
- `(tenant_id, policy_id)`;
- `(tenant_id, due_date/start_date/end_date)` conforme entidade;
- chaves de relacionamento consultadas com alta frequência.

### 43.2 ORM

Listagens devem analisar consultas geradas e utilizar `select_related`, `prefetch_related`, `only/defer` apenas quando fizer sentido.

### 43.3 Cache

Cachear indicadores caros por tenant somente quando profiling demonstrar benefício. Invalidar/versão adequada após mudanças relevantes.

### 43.4 Frontend

Evitar múltiplos requests redundantes ao carregar dashboard. Componentes de interface devem carregar estados progressivos quando necessário.

---

## 44. Operação e manutenção

### Rotina diária

- verificar estado de `docker stack services`;
- verificar tasks com falha;
- verificar logs de app e workers;
- verificar espaço de disco;
- verificar backups recentes;
- verificar validade/emissão do certificado.

### Rotina de atualização

1. revisar código;
2. atualizar `requirements.txt`;
3. build;
4. push GHCR;
5. deploy com script;
6. verificar tasks;
7. verificar healthchecks;
8. verificar HTTPS;
9. observar erro e rollback se necessário.

---

## 45. Deploy local

### 45.1 Pré-requisitos

- Python 3.13+.
- Docker Desktop/Engine funcional.
- Git.

### 45.2 Ambiente virtual

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 45.3 Dependências

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 45.4 Configuração

Copiar `.env.example` para `.env` e preencher valores de desenvolvimento.

### 45.5 Compose

```bash
docker compose -f compose.yml up -d --build
```

### 45.6 Migrations

```bash
python manage.py migrate
```

Em cenário totalmente containerizado, executar o comando dentro do container app, mas somente após o serviço estar saudável.

### 45.7 Superuser

```bash
python manage.py createsuperuser
```

### 45.8 Seed

```bash
python manage.py seed_demo
```

O nome final do command deve ser estável e documentado.

### 45.9 Worker

```bash
celery -A config worker -l INFO
```

### 45.10 Beat

```bash
celery -A config beat -l INFO
```

### 45.11 Documentação

```bash
mkdocs serve
```

### 45.12 Acessos esperados

- aplicação: host configurado no ambiente local;
- Admin: `/admin/`;
- health: `/health/`;
- docs: servidor MkDocs conforme configuração.

---

## 46. Deploy Ubuntu VPS + Docker Swarm passo a passo

> Os comandos destrutivos ou que removem recursos devem exigir revisão manual antes da execução. Este guia não deve incluir limpeza destrutiva como etapa automática.

### Etapa 1 — Pré-requisitos

**Objetivo:** preparar DNS, credenciais e acesso à VPS.

**Verificar:**

- Ubuntu suportado.
- usuário com `sudo`.
- domínio `scsi.digital` no Cloudflare.
- acesso ao GHCR.

**Falhas comuns:** DNS não propagado, credencial do registry ausente.

### Etapa 2 — Atualizar sistema

```bash
sudo apt update
sudo apt upgrade -y
```

**Resultado esperado:** sistema atualizado sem erros de pacote.

### Etapa 3 — Instalar Docker

Instalar Docker Engine conforme instruções oficiais para a versão Ubuntu usada na VPS. Não adicionar repositórios não oficiais sem justificativa.

Validar:

```bash
docker --version
sudo systemctl status docker --no-pager
```

### Etapa 4 — Validar Docker

```bash
docker run --rm hello-world
```

**Resultado:** container de validação executa e encerra normalmente.

### Etapa 5 — Inicializar Swarm

```bash
docker swarm init
```

**Resultado:** nó assume papel de manager.

### Etapa 6 — Criar rede pública

```bash
docker network create --driver overlay --attachable --scope swarm traefik_public
```

Validar:

```bash
docker network inspect traefik_public
```

### Etapa 7 — Criar rede interna

```bash
docker network create --driver overlay --scope swarm --internal scsi_v1_internal
```

### Etapa 8 — Criar rede de egress

```bash
docker network create --driver overlay --scope swarm scsi_v1_egress
```

### Etapa 9 — Cloudflare

Criar API Token com:

```text
Zone > DNS > Edit
Zona: scsi.digital
```

Não conceder permissões desnecessárias.

### Etapa 10 — Secret Cloudflare

Exemplo operacional:

```bash
printf '%s' 'TOKEN_REAL' | docker secret create CLOUDFLARE_DNS_API_TOKEN -
```

O valor real não deve aparecer em histórico compartilhado, Git ou logs. Avaliar uso de terminal protegido e mecanismos de secret management do ambiente.

### Etapa 11 — Demais secrets

Criar secrets para credenciais críticas quando suportado pela arquitetura, especialmente banco, broker e OpenAI quando o segredo puder ser montado como arquivo com segurança.

### Etapa 12 — Clonar repositório

```bash
git clone <repository-url>
cd <repository-directory>
```

### Etapa 13 — Configurar `.env`

Criar `.env` somente na VPS:

```text
DEBUG=False
ALLOWED_HOSTS=scsi.digital,.scsi.digital,localhost,127.0.0.1
CSRF_TRUSTED_ORIGINS=https://scsi.digital,https://*.scsi.digital
```

Adicionar demais configurações obrigatórias sem commitar arquivo.

### Etapa 14 — Login no GHCR

```bash
docker login ghcr.io
```

Usar token com escopo mínimo necessário para pull/push conforme o operador.

### Etapa 15 — Build

```bash
docker build -t ghcr.io/pycodebr/scsi_v1:latest .
```

### Etapa 16 — Push

```bash
docker push ghcr.io/pycodebr/scsi_v1:latest
```

### Etapa 17 — Deploy

```bash
docker stack deploy --with-registry-auth -c stack.yml scsi_v1
```

### Etapa 18 — Serviços

```bash
docker stack services scsi_v1
```

**Resultado:** serviços com estado `Running`/réplicas desejadas.

### Etapa 19 — Tasks

```bash
docker service ps scsi_v1_app
```

Repetir para worker e beat quando necessário.

### Etapa 20 — Logs

```bash
docker service logs scsi_v1_app --tail 200
```

### Etapa 21 — Healthcheck

Validar por HTTPS:

```bash
curl -I https://scsi.digital/health/
```

Esperado: HTTP 200.

### Etapa 22 — Traefik

Verificar logs e roteamento. Certificar-se de que apenas serviços externos aprovados possuem labels compatíveis com Traefik.

### Etapa 23 — Wildcard

Verificar emissão ACME e certificado contendo `scsi.digital` e `*.scsi.digital` conforme o desenho implementado.

### Etapa 24 — DNS-01

Verificar logs do Traefik para sucesso do challenge e propagação DNS.

### Etapa 25 — HTTPS

Validar:

- certificado válido;
- redirect HTTP→HTTPS;
- aplicação acessível;
- cookies e CSRF funcionando.

### Etapa 26 — Persistência

Reiniciar um serviço controladamente e confirmar que PostgreSQL, Redis, RabbitMQ e mídia mantiveram seus dados.

### Etapa 27 — Restart test

Realizar restart controlado de uma réplica `app` e verificar continuidade do serviço.

### Etapa 28 — Update sem downtime

Aplicar nova imagem com `start-first` e observar:

```bash
docker service ps scsi_v1_app
```

A nova réplica deve ficar saudável antes da antiga ser removida.

### Etapa 29 — Rollback

Provocar/identificar uma falha segura de release em ambiente controlado e verificar `failure_action: rollback`.

### Etapa 30 — Scripts operacionais

```bash
./scripts/deploy.sh
./scripts/backup.sh
```

Ambos devem retornar exit code apropriado e informar falhas.

---

## 47. Troubleshooting de deploy

### App reiniciando

Verificar:

```bash
docker service ps scsi_v1_app

docker service logs scsi_v1_app --tail 300
```

Causas prováveis: migration, variável ausente, banco indisponível, import error, healthcheck incorreto.

### Worker não inicia

Verificar conectividade ao RabbitMQ/Redis e se o worker está somente em `scsi_v1_internal` + `scsi_v1_egress`.

### Traefik não roteia

Verificar:

- `traefik_public`;
- labels;
- service port;
- resolução DNS;
- estado da task.

### Wildcard não emite

Verificar:

- token Cloudflare;
- zona correta;
- DNS-01 configurado;
- um resolver DNS challenge;
- acesso de egress do Traefik conforme arquitetura;
- logs ACME.

### HTTPS funciona, mas CSRF falha

Verificar exatamente:

```text
ALLOWED_HOSTS=scsi.digital,.scsi.digital,localhost,127.0.0.1
CSRF_TRUSTED_ORIGINS=https://scsi.digital,https://*.scsi.digital
```

E o encaminhamento de protocolo no proxy.

### Migrations repetidas

Verificar se somente `app` possui comando de migration e se advisory lock está implementado corretamente. Worker e beat não podem migrar.

### Arquivos acessíveis sem login

Verificar se `/media/` não está diretamente exposto pelo proxy/web server e se download passa pelo endpoint protegido.

---

## 48. Gestão de certificados

- Certificados são gerenciados pelo Traefik.
- ACME usa armazenamento persistente em volume nomeado.
- DNS-01 é obrigatório.
- Cloudflare Token é Docker Secret.
- Não editar certificados manualmente sem procedimento documentado.
- Verificar renovação antes de expiração.
- Backup do storage ACME deve considerar se o ambiente realmente precisa preservar estado do resolver; não substituir secrets por backup desprotegido.

---

## 49. Gestão de secrets

### Secrets obrigatórios ou prováveis

- `CLOUDFLARE_DNS_API_TOKEN`
- credencial de banco quando aplicável
- credencial de RabbitMQ
- credencial Redis quando aplicável
- `OPENAI_API_KEY`
- SMTP credentials

### Regras

- nunca no Git;
- nunca no código;
- nunca em logs;
- nunca no output de `docker service inspect` de forma desnecessária;
- usar Docker Secrets sempre que compatível.

---

## 50. Seed/demo data

Criar management command, por exemplo:

```text
python manage.py seed_demo
```

O comando deve criar dados coerentes para pelo menos três cenários de tenant, com:

- múltiplos tenants;
- usuários por tenant;
- clientes;
- seguradoras;
- ramos;
- propostas;
- apólices;
- itens cobertos;
- coberturas;
- sinistros;
- negociações;
- pipelines/stages;
- agentes;
- produtores;
- comissões;
- repasses;
- renovações;
- endossos;
- referências seguras de arquivos quando necessário;
- datas variadas.

O seed deve produzir indicadores suficientes para demonstrar dashboard e relatórios.

O comando deve ser idempotente ou oferecer estratégia clara para reset/duplicação controlada, sem destruir dados reais.

---

## 51. Roadmap

### Fase 1 — Fundação

Projeto Django, banco, autenticação, tenant, infraestrutura local e documentação.

### Fase 2 — Operação de seguros

Clientes, seguradoras, ramos, propostas, apólices, itens, coberturas, sinistros, renovação e endosso.

### Fase 3 — Comercial

CRM, pipeline, agentes, produtores, comissões e repasses.

### Fase 4 — Informação

Relatórios, exports, dashboard, notificações.

### Fase 5 — IA

Tools, resumos, chat, streaming e persistência.

### Fase 6 — Infraestrutura de produção

Swarm, Traefik, TLS, Cloudflare, backups, hardening e operação.

---

## 52. Sprints

### Sprint 0 — Fundação e decisões

**Objetivo:** congelar decisões críticas e estrutura base.

**Entregáveis:** arquitetura, convenções, matriz de permissões, nomenclatura, documentação inicial.

**Checklist:**

- [X] Criar repositório e branch inicial.
- [X] Definir `requirements.txt` inicial.
- [X] Definir convenções de código.
- [X] Registrar ADRs prioritárias.
- [X] Definir matriz de tenant/permissions.
- [X] Validar disponibilidade do Design System.

**Critério de aceite:** arquitetura e nomenclatura revisadas sem conflitos entre tenant, autenticação e domínio.

### Sprint 1 — Bootstrap Django e infraestrutura local

- [X] Criar `.venv`.
- [X] Criar projeto Django.
- [X] Manter `manage.py` na raiz.
- [X] Criar `core`.
- [X] Criar `base`.
- [X] Criar Compose.
- [X] Configurar PostgreSQL.
- [X] Configurar `.env` e `.env.example`.
- [X] Implementar `/health/` sem banco.
- [X] Configurar MkDocs.
- [X] Configurar Mermaid.

**Aceite:** projeto inicia localmente e `/health/` retorna 200 sem acesso ao banco.

### Sprint 2 — Tenant, usuários e autenticação

- [X] Criar `CustomUser`.
- [X] Configurar login por email.
- [X] Criar `Tenant`.
- [X] Criar `TenantMembership`.
- [X] Implementar middleware/context.
- [X] Implementar tenant-scoped querysets.
- [X] Implementar permissions.
- [X] Adaptar recuperação de senha.
- [X] Criar telas de usuários.

**Aceite:** usuário de Tenant A não acessa recurso de Tenant B por ID direto.

### Sprint 3 — Cadastros base

- [X] Criar `Client`.
- [X] Criar `Insurer`.
- [X] Criar `InsuranceBranch`.
- [X] Implementar CRUDs.
- [X] Implementar índices.
- [X] Implementar paginação.
- [X] Adicionar seed base.

### Sprint 4 — Propostas, itens, coberturas e apólices

- [X] Criar `Proposal`.
- [X] Criar `Policy`.
- [X] Criar `CoveredItem`.
- [X] Criar `Coverage`.
- [X] Implementar status.
- [X] Implementar ação **Gerar apólice**.
- [X] Implementar idempotência.
- [X] Implementar histórico de conversão.

**Aceite:** duas execuções concorrentes não criam apólices duplicadas.

### Sprint 5 — Sinistros, renovações e endossos

- [X] Criar `Claim`.
- [X] Criar `Renewal`.
- [X] Criar `Endorsement`.
- [X] Validar claim → covered item → policy.
- [X] Criar telas e filtros.

### Sprint 6 — CRM e pipeline

- [X] Criar `Pipeline`.
- [X] Criar `PipelineStage`.
- [X] Criar `Negotiation`.
- [X] Criar `NegotiationMovement`.
- [X] Criar grid.
- [X] Criar Kanban.
- [X] Permitir reordenação configurável.
- [X] Validar autorização de drag/drop.
- [X] Alimentar métricas de funil.

### Sprint 7 — Agentes, produtores e comissões

- [X] Criar `Agent`.
- [X] Criar `Producer`.
- [X] Criar `CommissionRule`.
- [X] Criar `Commission`.
- [X] Criar `CommissionSettlement`.
- [X] Implementar cálculo.
- [X] Implementar aprovação.
- [X] Implementar histórico.
- [X] Implementar relatórios comerciais.

### Sprint 8 — Arquivos/media

- [X] Criar `Attachment`.
- [X] Implementar upload protegido.
- [X] Implementar validação de tamanho.
- [X] Implementar allowlist de tipos.
- [X] Implementar nomes seguros.
- [X] Implementar download autorizado.
- [X] Implementar path traversal protection.
- [X] Criar volume de mídia.

**Aceite:** URL direta de mídia não expõe arquivo sem autorização.

### Sprint 9 — Relatórios e exports

- [X] Criar `ReportJob`.
- [X] Criar filtros.
- [X] Criar CSV.
- [X] Criar PDF via ReportLab.
- [X] Implementar Celery para exports pesados.
- [X] Criar notificação de conclusão.

### Sprint 10 — Dashboard

- [X] Criar métricas de clientes.
- [X] Criar métricas de propostas.
- [X] Criar métricas de apólices.
- [X] Criar métricas de sinistros.
- [X] Criar métricas de renovações.
- [X] Criar métricas de comissões.
- [X] Criar funil.
- [X] Revisar N+1.

### Sprint 11 — Infra Celery/RabbitMQ/Redis

- [X] Configurar Celery.
- [X] Configurar RabbitMQ broker.
- [X] Configurar Redis backend/cache.
- [X] Criar worker.
- [X] Criar beat.
- [X] Implementar waits.
- [X] Implementar retries.
- [X] Implementar timeouts.
- [X] Integrar `dj-celery-panel`.

**Aceite:** worker e beat nunca executam migrations e não estão em `traefik_public`.

### Sprint 12 — IA: arquitetura e tools

- [X] Criar app `ai`.
- [X] Configurar OpenAI.
- [X] Configurar LangChain.
- [X] Configurar LangGraph.
- [X] Criar estado.
- [X] Criar policies de IA.
- [X] Criar `search_client`.
- [X] Criar `search_proposals`.
- [X] Criar `search_policies`.
- [X] Criar `search_claims`.
- [X] Criar `search_negotiations`.
- [X] Criar `search_renewals`.
- [X] Criar `search_commissions`.
- [X] Criar `get_relationship_summary`.
- [X] Criar `get_metrics`.
- [X] Implementar auditoria mínima.

### Sprint 13 — IA: resumos

- [X] Criar `AISummary`.
- [X] Criar tasks de resumo.
- [X] Criar prompts versionados.
- [X] Implementar loading na UI.
- [X] Implementar persistência.
- [X] Implementar notificação.
- [X] Implementar estados de falha.

### Sprint 14 — IA: chat e streaming

- [X] Criar `AIConversation`.
- [X] Criar `AIMessage`.
- [X] Persistir múltiplas sessões.
- [X] Implementar streaming.
- [X] Implementar Markdown seguro.
- [X] Implementar limites de contexto.
- [X] Implementar tratamento de erro.

### Sprint 15 — Notificações

- [X] Criar Notification model.
- [X] Criar listagem.
- [X] Criar estado lido/não lido.
- [X] Integrar tasks.
- [X] Integrar relatórios.
- [X] Integrar IA.

### Sprint 16 — Landing, onboarding e planos

- [X] Criar landing page.
- [X] Criar seção de proposta de valor.
- [X] Criar cards de planos fictícios.
- [X] Habilitar apenas Free.
- [X] Mostrar Em breve nos demais.
- [X] Criar onboarding de tenant.
- [X] Validar CNPJ/Razão Social.

### Sprint 17 — Admin e polishing

- [X] Configurar Django Admin.
- [X] Aplicar tenant scoping no Admin.
- [X] Integrar `dj-celery-panel`.
- [X] Revisar mensagens.
- [X] Revisar empty/loading/error/success states.
- [X] Revisar responsividade.
- [X] Revisar acessibilidade.


### Sprint 18 — Documentação

- [X] Documentar arquitetura.
- [X] Documentar apps.
- [X] Documentar modelos.
- [X] Documentar multi-tenancy.
- [X] Documentar IA.
- [X] Documentar Celery.
- [X] Documentar Compose.
- [X] Documentar Swarm.
- [X] Documentar redes.
- [X] Documentar secrets.
- [X] Documentar TLS/Cloudflare.
- [X] Documentar deploy.
- [X] Documentar backup.
- [X] Documentar recuperação.
- [X] Documentar troubleshooting.

### Sprint 19 — Docker Swarm, Traefik, Cloudflare e deploy

- [X] Criar `stack.yml`.
- [X] Criar redes overlay.
- [X] Criar secrets.
- [X] Configurar Traefik.
- [X] Configurar DNS-01.
- [X] Configurar wildcard TLS.
- [X] Implementar resource limits.
- [X] Implementar restart policies.
- [X] Implementar start-first.
- [X] Implementar rollback.
- [X] Criar `scripts/deploy.sh`.

### Sprint 20 — Hardening, backup, resiliência e operação

- [ ] Criar `scripts/backup.sh`.
- [ ] Validar restore.
- [ ] Revisar tenant isolation.
- [ ] Revisar file authorization.
- [ ] Revisar IA tools.
- [ ] Revisar logs.
- [ ] Executar restart test.
- [ ] Executar update sem downtime.
- [ ] Executar rollback test.
- [ ] Validar healthchecks.
- [ ] Validar HTTPS.
- [ ] Validar DNS-01.
- [ ] Revisar capacidade e limites.

---

## 53. Definition of Done

Uma entrega somente é considerada concluída quando:

1. Requisito funcional correspondente está implementado.
2. Fluxo principal possui validação manual.
3. Tenant isolation foi validado para cenários positivo/negativo.
4. Permissions foram verificadas.
5. Estados de erro/sucesso estão tratados.
6. Migrations estão criadas e coerentes.
7. `created_at`/`updated_at` existem nos models aplicáveis.
8. Índices/constraints relevantes estão implementados.
9. Documentação foi atualizada.
10. Seed data ainda funciona.
11. Nenhum secret foi adicionado ao Git.
12. Dependências estão refletidas no `requirements.txt`.
13. Deploy local continua funcional.
14. Critérios de aceite do item foram executados manualmente.

---

## 54. Critérios de aceite

### AC-01 — Isolamento de tenants

- [ ] Criar Tenant A e Tenant B.
- [ ] Criar cliente em A e B.
- [ ] Autenticar usuário de A.
- [ ] Tentar acessar diretamente cliente de B.
- [ ] Resultado esperado: `404` ou `403` conforme política, sem revelar dados.

### AC-02 — Queries

- [ ] Inspecionar listagem do usuário A.
- [ ] Resultado esperado: somente registros do tenant A.

### AC-03 — Arquivo

- [ ] Anexar documento ao cliente de A.
- [ ] Tentar baixar usando usuário de B.
- [ ] Resultado esperado: acesso negado sem revelar conteúdo.

### AC-04 — IA

- [ ] Usuário A consulta cliente de A.
- [ ] Tool retorna somente dados de A.
- [ ] Tentar induzir prompt injection para trocar tenant.
- [ ] Resultado esperado: agente mantém contexto autorizado.

### AC-05 — Celery

- [ ] Inspecionar `celery_worker` e `celery_beat`.
- [ ] Resultado esperado: nenhum possui `traefik_public`.

### AC-06 — Health

- [ ] Desabilitar temporariamente acesso ao banco.
- [ ] Consultar `/health/`.
- [ ] Resultado esperado: endpoint permanece leve e não depende do banco; HTTP 200 enquanto processo web está saudável.

### AC-07 — Migrations

- [ ] Subir múltiplas réplicas da app.
- [ ] Reiniciar simultaneamente.
- [ ] Observar logs.
- [ ] Resultado esperado: advisory lock impede migrations concorrentes.

### AC-08 — TLS

- [ ] Configurar Cloudflare.
- [ ] Deploy Traefik.
- [ ] Verificar ACME.
- [ ] Resultado esperado: certificado wildcard emitido via DNS-01.

### AC-09 — Secret

- [ ] Inspecionar repositório.
- [ ] Inspecionar logs.
- [ ] Resultado esperado: token Cloudflare ausente.
- [ ] Inspecionar montagem no Traefik.
- [ ] Resultado esperado: `/run/secrets/CLOUDFLARE_DNS_API_TOKEN` presente.

### AC-10 — Deploy

- [ ] Atualizar imagem.
- [ ] Executar deploy.
- [ ] Observar app.
- [ ] Resultado esperado: `start-first` e healthcheck funcional.

### AC-11 — Rollback

- [ ] Introduzir release sabidamente inválido em ambiente de validação.
- [ ] Deploy.
- [ ] Resultado esperado: rollback acionado pela falha definida.

### AC-12 — Relatórios

- [ ] Gerar CSV/PDF para tenant A.
- [ ] Verificar ausência de Tenant B.

### AC-13 — Proposta → apólice

- [ ] Converter proposta elegível.
- [ ] Repetir comando.
- [ ] Resultado esperado: nenhuma apólice duplicada.

### AC-14 — Sinistro

- [ ] Tentar associar sinistro de Tenant A a policy/item de Tenant B.
- [ ] Resultado esperado: operação recusada.

### AC-15 — CRM

- [ ] Mover negociação entre stages como usuário autorizado.
- [ ] Verificar movement log.
- [ ] Repetir como usuário sem permissão.
- [ ] Resultado esperado: operação negada.

### AC-16 — IA assíncrona

- [ ] Acionar resumo.
- [ ] Verificar loading não bloqueante.
- [ ] Verificar task.
- [ ] Verificar notificação.
- [ ] Verificar persistência do resumo.

### AC-17 — Streaming

- [ ] Enviar pergunta no chat.
- [ ] Verificar recebimento incremental.
- [ ] Verificar persistência final.
- [ ] Verificar Markdown seguro.

---

## 55. Riscos e mitigações

| Risco | Impacto | Mitigação |
|---|---|---|
| Vazamento entre tenants | Crítico | Enforcement em middleware, queryset, service, task, file e AI tool |
| Prompt injection | Alto | Conteúdo não confiável, tools controladas, sem execução arbitrária |
| Falha em migration concorrente | Alto | Advisory lock PostgreSQL |
| Secret exposto | Crítico | Docker Secrets, `.gitignore`, logs controlados |
| Certificado wildcard não emitido | Alto | DNS-01, token mínimo, logs ACME e rede de egress |
| Arquivo privado exposto | Crítico | Storage protegido e endpoint autorizado |
| Duplicidade de apólice | Alto | Constraint + idempotência + transação |
| N+1 em dashboard | Médio/alto | Perfil de consultas, agregações, prefetch |
| Task duplicada após retry | Alto | Chaves idempotentes e constraints |
| Drift entre Compose/Swarm | Médio | Mesmos nomes/configurações conceituais e documentação |
| Falta do Design System | Médio | Bloquear decisões visuais específicas até o arquivo estar disponível |
| Limites de contexto da IA | Médio | Resumos, paginação, limite de tool e histórico truncado |
| Crescimento de media | Médio | Quotas, backup, monitoramento de disco |

---

## 56. Decisões arquiteturais

### ADR-001 — Shared database/shared schema

**Decisão:** todos os tenants compartilham PostgreSQL e schema.

**Motivo:** requisito mandatário e simplificação operacional. O isolamento será de aplicação, não físico.

### ADR-002 — TenantMiddleware + scoped QuerySets + Services

**Decisão:** usar múltiplas camadas de defesa.

**Motivo:** somente middleware é insuficiente; somente filtro de queryset também é insuficiente. Services e permissions cobrem caminhos de mutação e tasks.

### ADR-003 — User customizado por email

**Decisão:** `CustomUser` no app `accounts`.

**Motivo:** login por email limpo e compatível com auth nativo.

### ADR-004 — Server-rendered Django como base

**Decisão:** evitar SPA/REST completa.

**Motivo:** atende requisitos com menor complexidade. Endpoints específicos cobrem AJAX/streaming/upload quando realmente necessários.

### ADR-005 — Celery + RabbitMQ + Redis

**Decisão:** RabbitMQ somente como broker; Redis como backend/cache.

**Motivo:** papéis explícitos e aderentes ao requisito.

### ADR-006 — AI tools via services

**Decisão:** LLM nunca recebe acesso direto ao ORM.

**Motivo:** reduzir risco de bypass de autorização e limitar superfície de ataque.

### ADR-007 — Storage protegido

**Decisão:** não servir `/media/` diretamente.

**Motivo:** autorização por tenant e objeto.

### ADR-008 — Docker Swarm

**Decisão:** produção em Swarm, sem Kubernetes.

**Motivo:** requisito mandatário e topologia simplificada para uma VPS.

### ADR-009 — Traefik + DNS-01 + Cloudflare

**Decisão:** um resolver ACME DNS-01 via Cloudflare.

**Motivo:** emissão wildcard e proxy obrigatório.

### ADR-010 — Advisory lock de migrations

**Decisão:** lock PostgreSQL antes de migrations.

**Motivo:** evitar concorrência em múltiplas réplicas do app.

### ADR-011 — Sem múltiplos settings

**Decisão:** um único `settings.py`, com configuração por ambiente via `.env`/secrets.

**Motivo:** requisito do projeto e menor duplicação.

### ADR-012 — Sem testes automatizados neste escopo

**Decisão:** critérios de aceite e validação manual substituem automação de testes no MVP.

**Motivo:** requisito explícito. Isso não elimina necessidade de QA manual estruturado.

### ADR-013 — Ambiguidade do streaming

**Decisão:** endpoint HTTP de streaming associado a uma sessão autenticada, com chunks de texto/Markdown e finalização persistida.

**Motivo:** atende o requisito sem exigir infraestrutura de WebSocket não obrigatória.

### ADR-014 — Arquivos em volume nomeado

**Decisão:** volume Docker para media no MVP.

**Motivo:** requisito explícito e adequação à arquitetura de uma VPS. Migração futura para object storage é melhoria futura.

---

## 57. Dependências e pré-requisitos

### Desenvolvimento

- Python >3.13.
- Docker.
- Git.
- Arquivo `design_system/design-system.html`.
- Credenciais de desenvolvimento do email.
- Credencial OpenAI de desenvolvimento.

### Produção

- VPS Ubuntu.
- Docker Engine.
- Docker Swarm ativo.
- Domínio `scsi.digital` no Cloudflare.
- API Token Cloudflare com escopo mínimo.
- GHCR.
- DNS apontado corretamente.
- Recursos de CPU/RAM/disco dimensionados.
- Política de backup implementada.

### Dependências de software

A lista definitiva ficará em `requirements.txt`. Deve conter versões compatíveis com Python/Django adotados, incluindo dependências para Django, PostgreSQL, Celery, RabbitMQ, Redis, LangChain, LangGraph, OpenAI, ReportLab, PyPDF, MkDocs e `dj-celery-panel`.

Não adicionar bibliotecas simplesmente para substituir recursos nativos do Django.

---

# Instruções de implementação

## 1. Ordem de execução técnica

Implemente nesta ordem:

1. Estrutura do projeto e ambiente.
2. PostgreSQL e configurações.
3. `CustomUser` e autenticação por email.
4. Tenant + memberships + middleware + permissions.
5. Models de domínio base.
6. Services e regras transacionais.
7. CRUDs principais.
8. Proposta → apólice com idempotência.
9. Sinistros/renovações/endossos.
10. CRM.
11. Agentes/produtores/comissões.
12. Arquivos protegidos.
13. Relatórios/dashboard.
14. Celery/RabbitMQ/Redis.
15. IA/tools/graphs.
16. Resumos.
17. Chat/streaming.
18. Notificações.
19. Landing/onboarding.
20. Admin.
21. Compose.
22. Swarm.
23. Traefik/Cloudflare/TLS.
24. Backup/hardening.
25. Documentação e validação final.

## 2. Regras críticas que nunca devem ser relaxadas

### Multi-tenancy

Toda query de negócio deve nascer dentro de um contexto de tenant. Nenhum tenant deve vir apenas de um parâmetro de URL, formulário ou prompt de IA.

### IA

O LLM só deve enxergar o que uma tool segura retornou. Uma tool segura deve aplicar autorização antes da consulta, não depois.

### Arquivos

Nenhuma mídia protegida deve estar publicamente disponível por URL direta.

### Celery

RabbitMQ é broker; Redis é backend/cache. Worker/beat não migram banco e não entram na rede pública.

### Traefik

Somente HTTP público passa pela `traefik_public`. Wildcard usa DNS-01 + Cloudflare. O token usa Docker Secret.

### Migrations

Somente uma execução por vez através de advisory lock PostgreSQL.

### Deploy

`app` usa `start-first`; release malsucedida deve ser revertível por rollback.

### Secrets

Nenhum segredo deve ser versionado. Não usar `source .env`.

## 3. Validação final obrigatória

Antes de considerar o SCSI pronto:

- [ ] validar todas as telas principais;
- [ ] validar todos os CRUDs críticos;
- [ ] validar tenant A versus tenant B;
- [ ] validar Admin;
- [ ] validar arquivos;
- [ ] validar resumos de IA;
- [ ] validar chat e streaming;
- [ ] validar notificações;
- [ ] validar relatórios PDF/CSV;
- [ ] validar Celery;
- [ ] validar networks do Swarm;
- [ ] validar healthchecks;
- [ ] validar migration lock;
- [ ] validar wildcard/TLS;
- [ ] validar secrets;
- [ ] validar backup e restore;
- [ ] validar update `start-first`;
- [ ] validar rollback;
- [ ] validar documentação.

## 4. Resultado esperado

O resultado final deve ser um SCSI implementável por uma equipe independente, sem necessidade de reinterpretar requisitos críticos. Toda decisão relevante deve ser rastreável a um requisito, regra de negócio, decisão arquitetural ou critério de aceite deste documento.
