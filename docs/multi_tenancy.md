# Arquitetura Multi-Tenant e Camadas de Defesa — SCSI

O isolamento entre corretoras (tenants) é o requisito de segurança mais crítico do SCSI. O sistema adota a estratégia **Shared Database / Shared Schema** (ADR-001) aliada a um modelo de **Defesa em Profundidade com 5 Camadas** (ADR-002 e Seção 17 do PRD).

```mermaid
graph TD
    req[Requisição HTTP / Task / Chat] --> L1[Camada 1: Resolução de Contexto<br/>TenantMiddleware]
    L1 --> L2[Camada 2: Autorização e RBAC<br/>TenantRequiredMixin & RoleRequiredMixin]
    L2 --> L3[Camada 3: Modelos & ORM Scoping<br/>TenantModel & TenantManager.for_tenant]
    L3 --> L4[Camada 4: Camada de Serviços<br/>Validação Cruzada de Integridade]
    L4 --> L5[Camada 5: Celery, IA & Admin<br/>Contexto Restrito em Background]
    L5 --> db[(PostgreSQL Shared DB)]
```

---

## 1. Princípios e Estratégia de Arquitetura

1. **Shared Database / Shared Schema (ADR-001):**
   - Todas as corretoras compartilham o mesmo banco de dados PostgreSQL e o mesmo schema relacional (`public`).
   - Elimina a complexidade operacional, o alto consumo de memória e a latência de migrações em dezenas ou centenas de schemas individuais.
2. **Identificador Obrigatório:**
   - Toda entidade de negócio possui obrigatoriamente uma chave estrangeira não nula para `tenants.Tenant`.
   - Índices compostos `['tenant', 'created_at']` garantem que buscas filtradas por tenant e ordenadas por tempo sejam indexadas e eficientes.
3. **Default Deny:**
   - Nenhuma consulta ao banco de dados em caminhos normais de aplicação pode executar `Model.objects.all()` sem filtro explícito de tenant.

---

## 2. As 5 Camadas de Defesa em Profundidade

### Camada 1 — Resolução de Contexto (`TenantMiddleware`)
O middleware [`tenants.middleware.TenantMiddleware`](file:///home/lucas/projetos/django/scsi/tenants/middleware.py) intercepta todas as requisições autenticadas:
1. **Validação de Sessão:** Lê `request.session.get('active_tenant_id')`.
2. **Validação de Vínculo:** Verifica se o usuário possui registro ativo em `TenantMembership` para o tenant solicitado e se o tenant está ativo (`is_active=True`).
3. **Fallback Automático:** Caso não haja tenant na sessão ou o vínculo seja inválido, seleciona o primeiro tenant ativo ao qual o usuário pertence.
4. **Injeção de Contexto:** Anexa `request.tenant` e `request.tenant_membership` ao objeto `request`. Se não houver vínculo válido, atribui `None`.
5. **Fallback de Superusuário:** Permite que administradores técnicos com `is_superuser=True` operem sob o contexto do tenant selecionado para suporte técnico.

### Camada 2 — Permissões de Acesso e RBAC
Implementado em [`tenants.permissions`](file:///home/lucas/projetos/django/scsi/tenants/permissions.py):
- **`TenantRequiredMixin`:** Garante que apenas requisições com `request.tenant` válido prossigam; do contrário, redireciona para onboarding ou exibe erro 403.
- **`RoleRequiredMixin`:** Valida o papel do usuário na corretora:
  - `OWNER`: Dono da corretora (onboarding, planos, configurações).
  - `ADMIN`: Administrador (gerenciamento de equipe e usuários).
  - `MANAGER`: Gerente (comissões, relatórios, exclusão de registros).
  - `OPERATIONAL`: Operador de seguros (cadastro e consultas operacionais).

### Camada 3 — Modelos e Managers (`TenantModel`)
Definido em [`base.models.TenantModel`](file:///home/lucas/projetos/django/scsi/base/models.py) e [`base.managers.TenantManager`](file:///home/lucas/projetos/django/scsi/base/managers.py):
- Todo modelo herda de `TenantModel`, ganhando a ForeignKey `tenant`.
- O método `.for_tenant(tenant)` em `TenantManager` retorna queryset vazio (`none()`) caso o tenant seja nulo, impedindo vazamentos acidentais:
  ```python
  def for_tenant(self, tenant):
      if tenant is None:
          return self.none()
      tenant_id = getattr(tenant, 'id', tenant)
      return self.filter(tenant_id=tenant_id)
  ```

### Camada 4 — Camada de Serviços e Integridade Relacional
Toda ação de negócio transacional (ex.: converter proposta em apólice, mover negócio no funil, anexar arquivos) é executada por classes de serviço:
- Os serviços recebem o `tenant` explicitamente e rejeitam objetos associados que pertençam a outros tenants.
- **Exemplo de proteção:** Ao converter uma proposta para apólice, o serviço valida que o `Client`, a `Insurer` e o `InsuranceBranch` referenciados pertencem rigorosamente ao mesmo `tenant`.

### Camada 5 — Tasks Assíncronas, Inteligência Artificial e Django Admin
- **Celery:** As tarefas assíncronas recebem o parâmetro `tenant_id` serializado em JSON e revalidam o tenant no início da execução.
- **AI Tools:** As ferramentas invocadas pelo agente LangGraph (ex.: `search_policies`, `search_claims`) recebem o tenant autenticado via closure/injetor e nunca expõem registros de terceiros no contexto do LLM.
- **Django Admin (Sprint 17):**
  - ModelAdmins herdam de [`TenantModelAdmin`](file:///home/lucas/projetos/django/scsi/base/admin.py).
  - Usuários staff que não são superusuários só visualizam registros pertencentes às suas corretoras.
  - O método `formfield_for_foreignkey` restringe os selects de chave estrangeira apenas a objetos do mesmo tenant.
  - Tentativas manuais de adulterar o formulário enviando ID de outro tenant são barradas no `save_model` com `PermissionDenied`.

---

## 3. Matriz de Isolamento por Entidade

| Modelo | Relação de Tenant | Mecanismo de Scoping no Admin e Queries |
|---|---|---|
| `Client` | Direta (`tenant`) | `ma.get_queryset`: `tenant=request.tenant` |
| `Insurer` | Direta (`tenant`) | `ma.get_queryset`: `tenant=request.tenant` |
| `Proposal` | Direta (`tenant`) | `ma.get_queryset`: `tenant=request.tenant` |
| `Policy` | Direta (`tenant`) | `ma.get_queryset`: `tenant=request.tenant` |
| `CoveredItem` | Direta (`tenant`) | Inline com `exclude=('tenant',)` + auto-save |
| `Coverage` | Direta (`tenant`) | Inline com `exclude=('tenant',)` + auto-save |
| `Claim` | Direta (`tenant`) | FKs de apólice e item restritos ao tenant |
| `Pipeline` | Direta (`tenant`) | `ma.get_queryset`: `tenant=request.tenant` |
| `PipelineStage` | Indireta (`pipeline__tenant`) | `tenant_lookup = 'pipeline__tenant'` |
| `Negotiation` | Direta (`tenant`) | FKs de cliente, funil e etapa restritos ao tenant |
| `Commission` | Direta (`tenant`) | Apólice restrita ao tenant |
| `Attachment` | Direta (`tenant`) | Download protegido via view com check de tenant |
| `AIConversation` | Direta (`tenant`) | Histórico indexado por sessão e tenant |
| `AIMessage` | Indireta (`conversation__tenant`) | `tenant_lookup = 'conversation__tenant'` |
| `Tenant` | Entidade Raiz | Não-superusuário visualiza apenas o próprio tenant |
| `TenantMembership` | Direta (`tenant`) | Não-superusuário visualiza apenas membros do próprio tenant |
| `CustomUser` | Indireta via `TenantMembership` | Staff visualiza apenas colegas de corretora |
