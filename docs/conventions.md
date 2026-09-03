# Convenções de Desenvolvimento e Padrões de Código — SCSI

Este documento define os padrões mandatórios de arquitetura, codificação, organização e segurança para o projeto **Sistema de Gestão para Corretora de Seguros Inteligente (SCSI)**, em conformidade com o `PRD.md`.

---

## 1. Idioma e Nomenclatura

- **Código-fonte:** 100% em **Inglês** (apps, modelos, classes, métodos, funções, variáveis, constantes, migrations, rotas internas, nomes de tabelas e campos do banco de dados).
- **Interface do Usuário (UI):** 100% em **Português Brasileiro (pt-BR)** (rótulos de formulário, títulos, mensagens de erro/sucesso, notificações, relatórios gerados para o usuário, textos do chat de IA).
- **Docstrings e comentários técnicos:** Preferencialmente em inglês ou português claro e objetivo, sem gírias.

---

## 2. Estilo de Código Python e Django

- **PEP 8:** Obrigatório em todos os arquivos Python.
- **Aspas simples:** Utilizar aspas simples `'...'` para strings normais em Python. Aspas duplas `"..."` são reservadas para docstrings de múltiplas linhas `"""..."""` ou quando a string contiver aspas simples internas.
- **Indentação:** 4 espaços por nível. Sem tabulações.
- **Tamanho de linha:** Máximo de 100 caracteres por linha.
- **Type Hints:** Obrigatórios nas assinaturas de serviços (`services.py`), ferramentas de IA (`ai/tools/`), tasks do Celery (`tasks.py`) e métodos auxiliares complexos.
- **Imports:** Ordenados conforme PEP 8 (standard library, third-party/Django, first-party/projeto), agrupados e sem imports curinga (`from x import *` é proibido).

---

## 3. Padrões de Arquitetura por Camada

### 3.1 Views (Camada de Apresentação)
- **Class-Based Views (CBVs):** Utilizar `ListView`, `DetailView`, `CreateView`, `UpdateView`, `DeleteView` ou `TemplateView` como padrão.
- **Views enxutas:** Views devem atuar exclusivamente como controladoras HTTP: autenticar, verificar permissões, extrair dados validados e delegar a lógica de negócio para a camada de serviços (`services.py`).
- **Respostas Assíncronas / AJAX:** Endpoints específicos que retornem JSON ou chunks de streaming quando estritamente necessários (ex.: status de job, streaming de IA).

### 3.2 Services (Camada de Negócio)
- **Localização:** Cada app possui um módulo `services.py` (ou pacote `services/` quando houver subdivisão relevante).
- **Regras transacionais:** Qualquer operação de escrita que envolva mais de uma entidade, altere estados de máquina ou gere artefatos (ex.: proposta para apólice, movimentação no CRM, apuração de comissões) **DEVE** ser implementada em um serviço encapsulado com `@transaction.atomic`.
- **Validação de Domínio:** A camada de serviços é a guardiã das invariantes de negócio e validações cruzadas.

### 3.3 Models e Managers (Camada de Dados)
- **Base Comum:** Todo modelo de negócio **DEVE** herdar de `TimeStampedModel` (disponível no app `base`), contendo `created_at` e `updated_at`.
- **Tenant FK:** Todo modelo pertencente ao escopo de corretora **DEVE** possuir um campo FK explícito para `tenants.Tenant`:
  ```python
  tenant = models.ForeignKey(
      'tenants.Tenant',
      on_delete=models.CASCADE,
      related_name='%(app_label)s_%(class)s_set',
      index=True
  )
  ```
- **Managers e QuerySets:** Cada modelo escopado por tenant deve utilizar um `TenantManager` ou `TenantQuerySet` customizado que ofereça métodos utilitários, como `.for_tenant(tenant)`.
- **Regra Crítica de Isolamento:** **NUNCA** recuperar um objeto por chave primária direta fornecida pelo usuário sem filtrar pelo tenant ativo.
  - ❌ Proibido: `Proposal.objects.get(pk=proposal_id)`
  -  Correto: `Proposal.objects.filter(tenant=request.tenant).get(pk=proposal_id)` ou `get_object_or_404(Proposal.objects.for_tenant(request.tenant), pk=proposal_id)`

### 3.4 Signals
- **Uso Restrito:** Arquivos `signals.py` devem existir apenas no app correspondente e ser restritos a efeitos colaterais técnicos (ex.: limpeza de arquivos órfãos em storage).
- **Proibição:** **NÃO** utilizar signals para regras críticas de negócio, mutações em cascata de domínio ou orquestrações complexas. A lógica deve ser explícita na camada de serviços.

### 3.5 Tasks do Celery (`tasks.py`)
- **Payload Mínimo e Seguro:** Tasks do Celery devem receber apenas identificadores primitivos e metadados de rastreabilidade:
  ```python
  {
      'tenant_id': str(tenant.id),
      'user_id': str(user.id),
      'object_id': str(object.id),
      'correlation_id': str(correlation_id)
  }
  ```
- **Revalidação no Worker:** O worker do Celery **DEVE** revalidar a existência e o isolamento do tenant no início de sua execução.
- **Idempotência:** Tasks geradoras de artefatos (relatórios, apólices, notificações) devem ser idempotentes utilizando constraints de banco de dados ou travas lógicas.

---

## 4. Multi-Tenancy e Isolamento de Dados

1. **Shared Database / Shared Schema:** O banco de dados PostgreSQL é único e os dados de todos os tenants compartilham o mesmo schema relacional.
2. **Defesa em Profundidade (5 Camadas):**
   - **Camada 1 (Middleware):** `TenantMiddleware` resolve e valida o tenant a partir da sessão/associação do usuário autenticado e injeta `request.tenant` e `request.tenant_membership`.
   - **Camada 2 (Permissions):** Classes de permissão verificam se o usuário possui acesso ao tenant e o papel necessário (`OWNER`, `MANAGER`, etc.).
   - **Camada 3 (QuerySets):** Queries utilizam `.for_tenant(request.tenant)` de forma consistente.
   - **Camada 4 (Services):** Métodos de serviço recebem `tenant` explicitamente como parâmetro inicial obrigatório.
   - **Camada 5 (Tasks e AI Tools):** Revalidação de autorização antes de qualquer leitura ou escrita.
3. **Namespace de Cache:**
   - Chaves no Redis devem obrigatoriamente seguir a estrutura:
     `scsi:{tenant_id}:{resource}:{version}:{key}`

---

## 5. Segurança e Proteção de Dados

- **Proteção CSRF:** Habilitada em todos os formulários e requisições de mutação via `{% csrf_token %}` e cookies `HttpOnly`/`Secure`.
- **Sanitização de Markdown:** Respostas da IA devem ser renderizadas com sanitização estrita via `bleach`, impedindo injeção de HTML e scripts (`<script>`, `<iframe>`, `onclick`).
- **Arquivos e Mídias:** A pasta `/media/` **NUNCA** é exposta publicamente pelo servidor web. Todo download é intermediado por uma view autenticada e autorizada no app `files`, validando tenant e permissão de acesso ao objeto.
- **Prevenção de Path Traversal:** Upload de anexos deve renomear arquivos para UUIDs ou hashes seguros, descartando caminhos originais informados pelo cliente.
- **Zero Secrets em Código/Git:** Nenhuma chave de API, senha ou segredo pode ser commitada no Git. Variáveis de ambiente e Docker Secrets são as únicas fontes autorizadas.

---

## 6. Interface com IA (LangChain / LangGraph)

- **Subsistema Não Confiável:** O LLM é tratado como um ator externo potencialmente vulnerável a prompt injection.
- **Zero Acesso Direto ao ORM:** O modelo de linguagem **NUNCA** acessa o Django ORM ou executa SQL diretamente.
- **Tools Seguras:** As tools fornecidas ao agente são funções Python isoladas que:
  1. Recebem explicitamente o `tenant_id` e o `user_id` injetados pela sessão do sistema, fora do alcance de manipulação pelo prompt do usuário.
  2. Executam consultas exclusivamente através da camada de serviços com tenant-scope.
  3. Retornam dados higienizados e formatados.
- **Ações de Escrita:** Qualquer modificação sugerida pela IA deve passar por confirmação explícita do usuário na interface.

---

## 7. Critérios de Qualidade e Definition of Done (DoD)

Para que uma funcionalidade seja aceita:
1. Requisito funcional atendido e aderente ao `PRD.md`.
2. Código formatado conforme convenções (PEP 8, aspas simples, nomenclatura em inglês).
3. Isolamento multi-tenant rigorosamente garantido (testado positivamente para o Tenant A e negativamente para o Tenant B).
4. Matriz de permissões validada para todos os papéis impactados.
5. Models possuem `TimeStampedModel`, índices pertinentes e constraints de unicidade compostas com `tenant`.
6. Migrations geradas e testadas.
7. Interface visual alinhada com as classes e componentes de `design_system/design-system.html`.
8. Nenhum secret adicionado ao controle de versão.
