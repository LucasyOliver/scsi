# Modelos de Dados e Esquema de Banco — SCSI

O SCSI utiliza o PostgreSQL como banco de dados relacional principal sob o modelo **Shared Database / Shared Schema** (ADR-001). Todas as entidades de negócio herdam de `TenantModel` e possuem carimbos de data/hora automáticos (`created_at` e `updated_at`).

```mermaid
erDiagram
    TENANT ||--o{ TENANT_MEMBERSHIP : possui
    CUSTOM_USER ||--o{ TENANT_MEMBERSHIP : participa
    
    TENANT ||--o{ CLIENT : cadastra
    TENANT ||--o{ INSURER : homologa
    TENANT ||--o{ INSURANCE_BRANCH : configura
    
    CLIENT ||--o{ PROPOSAL : solicita
    INSURER ||--o{ PROPOSAL : subscreve
    INSURANCE_BRANCH ||--o{ PROPOSAL : categoriza
    
    PROPOSAL ||--o| POLICY : "converte em"
    POLICY ||--o{ COVERED_ITEM : contem
    COVERED_ITEM ||--o{ COVERAGE : especifica
    POLICY ||--o{ ENDORSEMENT : modifica
    POLICY ||--o{ RENEWAL : renova
    
    POLICY ||--o{ CLAIM : notifica
    COVERED_ITEM ||--o{ CLAIM : sinistrado
    
    TENANT ||--o{ PIPELINE : estrutura
    PIPELINE ||--o{ PIPELINE_STAGE : sequencia
    CLIENT ||--o{ NEGOTIATION : negocia
    PIPELINE_STAGE ||--o{ NEGOTIATION : estagio
    NEGOTIATION ||--o{ NEGOTIATION_MOVEMENT : historico
    
    POLICY ||--o{ COMMISSION : gera
    COMMISSION ||--o{ COMMISSION_SETTLEMENT : liquida
    PRODUCER ||--o{ COMMISSION_SETTLEMENT : recebe
```

---

## 1. Modelos Base Abstratos (`base`)

### `TimeStampedModel`
- **Tabela:** Abstrata (sem tabela própria).
- **Campos:**
  - `created_at` (`DateTimeField`, `auto_now_add=True`, indexado implicitamente).
  - `updated_at` (`DateTimeField`, `auto_now=True`).
- **Ordenação padrão:** `['-created_at']`.

### `TenantModel` (Herda de `TimeStampedModel`)
- **Tabela:** Abstrata.
- **Campos:**
  - `tenant` (`ForeignKey(tenants.Tenant, on_delete=CASCADE, related_name='%(app_label)s_%(class)s_set', db_index=True)`).
- **Índices:** `Index(fields=['tenant', 'created_at'])`.
- **Manager:** `TenantManager`.

---

## 2. Autenticação e Usuários (`accounts`)

### `CustomUser` (Herda de `AbstractBaseUser`, `PermissionsMixin`, `TimeStampedModel`)
- **Tabela:** `accounts_customuser`
- **Campos:**
  - `email` (`EmailField`, único, `db_index=True`, normalizado).
  - `first_name` (`CharField(150)`).
  - `last_name` (`CharField(150)`).
  - `phone` (`CharField(20)`, opcional).
  - `is_active` (`BooleanField`, default=True).
  - `is_staff` (`BooleanField`, default=False).
  - `date_joined` (`DateTimeField`, `default=timezone.now`).

---

## 3. Corretoras e Associação (`tenants`)

### `Tenant` (Herda de `TimeStampedModel`)
- **Tabela:** `tenants_tenant`
- **Campos:**
  - `id` (`UUIDField`, primary_key=True, default=uuid.uuid4).
  - `name` (`CharField(120)`): Nome fantasia da corretora.
  - `legal_name` (`CharField(180)`): Razão social.
  - `tax_id` (`CharField(18)`, único, indexado): CNPJ validado.
  - `slug` (`SlugField(120)`, único, indexado): Identificador para URLs.
  - `plan` (`CharField(20)`, choices: `FREE`, `PRO`, `ENTERPRISE`, default=`FREE`).
  - `is_active` (`BooleanField`, default=True).

### `TenantMembership` (Herda de `TimeStampedModel`)
- **Tabela:** `tenants_tenantmembership`
- **Campos:**
  - `user` (`ForeignKey(CustomUser, on_delete=CASCADE, related_name='tenant_memberships')`).
  - `tenant` (`ForeignKey(Tenant, on_delete=CASCADE, related_name='memberships')`).
  - `role` (`CharField(20)`, choices: `OWNER`, `ADMIN`, `MANAGER`, `OPERATIONAL`).
  - `is_active` (`BooleanField`, default=True).
- **Restrição de Unicidade:** `unique_together = ('user', 'tenant')`.

---

## 4. Clientes e Seguradoras (`clients`, `insurers`)

### `Client` (Herda de `TenantModel`)
- **Tabela:** `clients_client`
- **Campos:**
  - `name` (`CharField(150)`, indexado).
  - `person_type` (`CharField(2)`, choices: `PF`, `PJ`, default=`PF`).
  - `tax_id` (`CharField(18)`, indexado): CPF ou CNPJ.
  - `email` (`EmailField`, opcional).
  - `phone` (`CharField(20)`, opcional).
  - `address`, `city`, `state`, `postal_code`.
  - `notes` (`TextField`, opcional).
  - `is_active` (`BooleanField`, default=True).

### `Insurer` (Herda de `TenantModel`)
- **Tabela:** `insurers_insurer`
- **Campos:**
  - `name` (`CharField(150)`): Nome fantasia da seguradora.
  - `legal_name` (`CharField(180)`): Razão social.
  - `code` (`CharField(50)`, opcional): Código SUSEP / interno.
  - `tax_id` (`CharField(18)`, opcional): CNPJ.
  - `phone`, `email`, `website`, `support_phone`.
  - `is_active` (`BooleanField`, default=True).

---

## 5. Ramos, Propostas, Apólices e Sinistros (`insurance`, `claims`)

### `InsuranceBranch` (Herda de `TenantModel`)
- **Tabela:** `insurance_insurancebranch`
- **Campos:**
  - `name` (`CharField(100)`): Ex.: Automóvel, Vida, Residencial.
  - `code` (`CharField(30)`): Código de ramo (ex.: `AUTO`, `VIDA`).
  - `description` (`TextField`, opcional).
  - `is_active` (`BooleanField`, default=True).

### `Proposal` (Herda de `TenantModel`)
- **Tabela:** `insurance_proposal`
- **Campos:**
  - `number` (`CharField(50)`, indexado): Número da proposta.
  - `client` (`ForeignKey(Client, on_delete=PROTECT, related_name='proposals')`).
  - `insurer` (`ForeignKey(Insurer, on_delete=PROTECT, related_name='proposals')`).
  - `branch` (`ForeignKey(InsuranceBranch, on_delete=PROTECT, related_name='proposals')`).
  - `status` (`CharField(20)`, choices: `DRAFT`, `SUBMITTED`, `CONVERTED`, `CANCELLED`, `REJECTED`).
  - `premium_amount` (`DecimalField(12, 2)`): Valor do prêmio.
  - `issued_at` (`DateField`, default=timezone.now).

### `Policy` (Herda de `TenantModel`)
- **Tabela:** `insurance_policy`
- **Campos:**
  - `policy_number` (`CharField(80)`, indexado): Número da apólice emitida.
  - `proposal` (`OneToOneField(Proposal, null=True, blank=True, on_delete=SET_NULL)`).
  - `client` (`ForeignKey(Client, on_delete=PROTECT, related_name='policies')`).
  - `insurer` (`ForeignKey(Insurer, on_delete=PROTECT, related_name='policies')`).
  - `branch` (`ForeignKey(InsuranceBranch, on_delete=PROTECT, related_name='policies')`).
  - `status` (`CharField(20)`, choices: `ACTIVE`, `EXPIRED`, `CANCELLED`, `RENEWED`).
  - `start_date` (`DateField`): Início da vigência.
  - `end_date` (`DateField`): Fim da vigência.
  - `premium_amount` (`DecimalField(12, 2)`).
  - `commission_percentage` (`DecimalField(5, 2)`).

### `CoveredItem` (Herda de `TenantModel`)
- **Tabela:** `insurance_covereditem`
- **Campos:**
  - `proposal` (`ForeignKey(Proposal, null=True, blank=True, on_delete=CASCADE)`).
  - `policy` (`ForeignKey(Policy, null=True, blank=True, on_delete=CASCADE)`).
  - `item_type` (`CharField(30)`, choices: `VEHICLE`, `PROPERTY`, `LIFE`, `EQUIPMENT`, `OTHER`).
  - `description` (`CharField(255)`).
  - `identification_number` (`CharField(100)`, opcional: Chassi, Placa, Matrícula).
  - `external_reference` (`CharField(100)`, opcional).

### `Coverage` (Herda de `TenantModel`)
- **Tabela:** `insurance_coverage`
- **Campos:**
  - `covered_item` (`ForeignKey(CoveredItem, on_delete=CASCADE, related_name='coverages')`).
  - `name` (`CharField(120)`): Nome da cobertura (ex.: Compreensiva, RCF-V Danos Materiais).
  - `limit_amount` (`DecimalField(14, 2)`): Limite Máximo de Garantia (LMG).
  - `deductible_amount` (`DecimalField(12, 2)`): Valor da franquia.
  - `premium_amount` (`DecimalField(12, 2)`).

### `Endorsement` (Herda de `TenantModel`)
- **Tabela:** `insurance_endorsement`
- **Campos:**
  - `policy` (`ForeignKey(Policy, on_delete=PROTECT, related_name='endorsements')`).
  - `number` (`CharField(50)`).
  - `endorsement_type` (`CharField(30)`, choices: `MODIFICATION`, `INCLUSION`, `EXCLUSION`, `CANCELLATION`).
  - `status` (`CharField(20)`, choices: `DRAFT`, `APPLIED`, `CANCELLED`).
  - `effective_date` (`DateField`).
  - `premium_delta` (`DecimalField(12, 2)`, default=0.00).

### `Renewal` (Herda de `TenantModel`)
- **Tabela:** `insurance_renewal`
- **Campos:**
  - `policy` (`OneToOneField(Policy, on_delete=CASCADE, related_name='renewal_record')`).
  - `target_date` (`DateField`): Data alvo da renovação.
  - `status` (`CharField(20)`, choices: `PENDING`, `CONTACTED`, `IN_NEGOTIATION`, `RENEWED`, `LOST`).
  - `owner_user` (`ForeignKey(CustomUser, null=True, blank=True, on_delete=SET_NULL)`).
  - `renewed_policy` (`ForeignKey(Policy, null=True, blank=True, on_delete=SET_NULL)`).

### `Claim` (Herda de `TenantModel`)
- **Tabela:** `claims_claim`
- **Campos:**
  - `claim_number` (`CharField(50)`, indexado): Número do aviso de sinistro.
  - `policy` (`ForeignKey(Policy, on_delete=PROTECT, related_name='claims')`).
  - `covered_item` (`ForeignKey(CoveredItem, on_delete=PROTECT, related_name='claims')`).
  - `status` (`CharField(20)`, choices: `OPEN`, `UNDER_REVIEW`, `APPROVED`, `PAID`, `REJECTED`, `CLOSED`).
  - `event_date` (`DateField`): Data de ocorrência do fato.
  - `notice_date` (`DateField`): Data de comunicação à seguradora.
  - `amount` (`DecimalField(14, 2)`): Estimativa de prejuízo.
  - `indemnity_paid` (`DecimalField(14, 2)`).
  - `deductible_paid` (`BooleanField`, default=False).
  - `description` (`TextField`).

---

## 6. CRM e Comercial (`crm`)

### `Pipeline` (Herda de `TenantModel`)
- **Tabela:** `crm_pipeline`
- **Campos:** `name` (`CharField(100)`), `is_default` (`BooleanField`), `is_active` (`BooleanField`).

### `PipelineStage` (Herda de `models.Model`)
- **Tabela:** `crm_pipelinestage`
- **Campos:**
  - `pipeline` (`ForeignKey(Pipeline, on_delete=CASCADE, related_name='stages')`).
  - `name` (`CharField(100)`).
  - `order` (`PositiveIntegerField`, default=0, db_index=True).
  - `color` (`CharField(20)`).
  - `is_closed` (`BooleanField`).
  - `is_active` (`BooleanField`).

### `Negotiation` (Herda de `TenantModel`)
- **Tabela:** `crm_negotiation`
- **Campos:**
  - `client` (`ForeignKey(Client, on_delete=PROTECT, related_name='negotiations')`).
  - `pipeline` (`ForeignKey(Pipeline, on_delete=PROTECT, related_name='negotiations')`).
  - `stage` (`ForeignKey(PipelineStage, on_delete=PROTECT, related_name='negotiations')`).
  - `title` (`CharField(150)`).
  - `value_amount` (`DecimalField(12, 2)`).
  - `status` (`CharField(20)`, choices: `OPEN`, `WON`, `LOST`).
  - `expected_close_date` (`DateField`, opcional).

### `NegotiationMovement` (Herda de `TenantModel`)
- **Tabela:** `crm_negotiationmovement`
- **Campos:**
  - `negotiation` (`ForeignKey(Negotiation, on_delete=CASCADE, related_name='movements')`).
  - `from_stage` (`ForeignKey(PipelineStage, null=True, on_delete=SET_NULL)`).
  - `to_stage` (`ForeignKey(PipelineStage, on_delete=PROTECT)`).
  - `moved_by` (`ForeignKey(CustomUser, null=True, on_delete=SET_NULL)`).
  - `moved_at` (`DateTimeField`, auto_now_add=True).

---

## 7. Comissões e Repasses (`commissions`)

### `Agent` e `Producer` (Herda de `TenantModel`)
- **Tabela:** `commissions_agent` e `commissions_producer`
- **Campos:** `name`, `tax_id`, `email`, `phone`, `is_active`. O `Producer` referencia opcionalmente um `agent` via FK.

### `Commission` e `CommissionSettlement` (Herda de `TenantModel`)
- **Tabela:** `commissions_commission` e `commissions_commissionsettlement`
- **Campos:** Registro da comissão com `source_amount`, `percentage`, `commission_amount`, status (`PENDING`, `CONFIRMED`, `SETTLED`, `CANCELLED`). A liquidação agrupa comissões para pagamento com `approved_by` e `paid_at`.

---

## 8. Arquivos, Relatórios, Notificações e IA (`files`, `reports`, `notifications`, `ai`)

- **`Attachment` (`files`):** Armazena arquivos com validação de extensão, hash SHA-256 e `GenericForeignKey` para associação polimórfica com apólices, sinistros ou clientes.
- **`ReportJob` (`reports`):** Rastreia tarefas de exportação assíncronas com `report_type` (clientes, apólices, comissões, sinistros), `export_format` (`CSV`, `PDF`) e arquivo gerado.
- **`Notification` (`notifications`):** Notificações para `user` dentro de um `tenant` com campos `title`, `message`, `type` e flag `is_read`.
- **`AISummary` (`ai`):** Guarda resumos de IA associados polimorficamente via `content_type` e `object_id`.
- **`AIConversation` e `AIMessage` (`ai`):** Sessões de chat e histórico de mensagens geradas pelo agente inteligente.
- **`AIAuditLog` (`ai`):** Auditoria técnica com `tool_name`, `tool_params`, `execution_time_ms`, `success`, `error_message` e `trace_id`.
