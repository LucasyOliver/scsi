# Glossário de Domínio e Catálogo de Nomenclatura — SCSI

Este documento formaliza o vocabulário padronizado, os modelos de dados centrais e a resolução explícita de potenciais ambiguidades conceituais entre **Tenant**, **Autenticação** e **Domínio de Seguros**, satisfazendo o critério de aceite da **Sprint 0**.

---

## 1. Princípio Fundamental de Separação de Conceitos

Para evitar acoplamentos indevidos e vulnerabilidades de autorização, o SCSI estabelece três esferas conceituais totalmente desacopladas:

```text
┌────────────────────────────────────────────────────────┐
│             ESFERA 1: IDENTIDADE GLOBAL                │
│                 accounts.CustomUser                    │
│      (email, password_hash, is_active, is_staff)       │
└──────────────────────────┬─────────────────────────────┘
                           │ 1:N
                           ▼
┌────────────────────────────────────────────────────────┐
│             ESFERA 2: TENANCY & AFILIAÇÃO              │
│                tenants.TenantMembership                │
│     (tenant, user, role=[OWNER|MANAGER|...], active)   │
└──────────────────────────┬─────────────────────────────┘
                           │ 1:1 (opcional)
                           ▼
┌────────────────────────────────────────────────────────┐
│             ESFERA 3: DOMÍNIO COMERCIAL                │
│         commissions.Agent / commissions.Producer       │
│      (carteira, comissões, hierarquia, repasses)       │
└────────────────────────────────────────────────────────┘
```

---

## 2. Resolução de Conflitos e Desambiguação

### 2.1 `User` vs `Client`
- **`accounts.CustomUser`:** Indivíduo com credenciais de login no sistema (operadores, corretores, donos).
- **`clients.Client`:** O tomador do seguro (segurado/cliente da corretora, pessoa física com CPF ou pessoa jurídica com CNPJ). O `Client` **NUNCA** herda de `User` e não possui acesso ao painel do SCSI no MVP.

### 2.2 `User` vs `TenantMembership` vs `Agent` vs `Producer`
- **`CustomUser`:** Identidade única baseada em email, válida em todo o sistema.
- **`TenantMembership`:** Vínculo de autorização que associa um `CustomUser` a um `Tenant` específico com um determinado papel (`role`). Um usuário pode ser `OWNER` na Corretora Alpha e `PRODUCER` na Corretora Beta sem colisão de permissões.
- **`commissions.Agent`:** Parceiro comercial ou agência conveniada no domínio de corretagem. Representa a pessoa física ou jurídica que intermedeia negócios em lote. Pode ser vinculado a um `CustomUser` para login.
- **`commissions.Producer`:** O corretor/vendedor direto responsável pelo fechamento de propostas. Pode estar subordinado a um `Agent` ou ligado diretamente à corretora (`Tenant`).

### 2.3 `Proposal` vs `Policy`
- **`insurance.Proposal` (Proposta):** Cotação comercial ou intenção de contratação enviada à seguradora. Possui estados transitórios (`DRAFT`, `SUBMITTED`, `ANALYSIS`, `APPROVED`, `REJECTED`, `CONVERTED`).
- **`insurance.Policy` (Apólice):** Contrato definitivo emitido pela seguradora, gerado a partir de uma proposta aprovada. Contém vigência formal (`start_date`, `end_date`), número de apólice e relação com itens cobertos.
- **Regra de Conversão:** A ação "Gerar Apólice" é transacional e idempotente. Uma proposta convertida recebe `status='CONVERTED'` e o vínculo com a apólice criada, impedindo duplicações.

### 2.4 `CoveredItem` vs `Coverage`
- **`insurance.CoveredItem` (Item Coberto):** O bem físico ou pessoa segurada (ex.: Automóvel placa ABC-1234, Imóvel comercial, Vida do sócio).
- **`insurance.Coverage` (Cobertura):** A garantia específica contratada para aquele item (ex.: Colisão/Incêndio, Danos a Terceiros, Roubo/Furto), com capital segurado (`insured_amount`) e franquia (`deductible`).

### 2.5 `Claim` (Sinistro)
- **`claims.Claim`:** Ocorrência de sinistro acionando uma cobertura de um item coberto pertencente a uma apólice ativa.
- **Invariante de Isolamento:** O sinistro valida obrigatoriamente que a apólice e o item coberto pertencem exatamente ao mesmo `tenant` do sinistro.

---

## 3. Dicionário Canônico de Entidades e Nomenclatura

| Entidade no Código | App Django | Nome em Português | Descrição no Domínio |
|---|---|---|---|
| `Tenant` | `tenants` | Corretora | Entidade tenant proprietária de todos os dados operacionais |
| `TenantMembership` | `tenants` | Vínculo de Membro | Associação de usuário a corretora com papel e status |
| `CustomUser` | `accounts` | Usuário | Credencial e perfil de acesso autenticado |
| `Client` | `clients` | Cliente / Segurado | Pessoa física ou jurídica cliente da corretora |
| `Insurer` | `insurers` | Seguradora | Companhia de seguros parceira (ex.: Porto, Bradesco, Allianz) |
| `InsuranceBranch` | `insurance` | Ramo de Seguro | Segmento de seguro (ex.: Auto, Vida, Saúde, Residencial, RC) |
| `Proposal` | `insurance` | Proposta | Proposta ou cotação de seguro em negociação |
| `Policy` | `insurance` | Apólice | Apólice de seguro formalmente emitida e em vigor |
| `CoveredItem` | `insurance` | Item Coberto | Bem, patrimônio ou indivíduo coberto pela apólice |
| `Coverage` | `insurance` | Cobertura | Garantia financeira específica contratada para um item |
| `Claim` | `claims` | Sinistro | Aviso e acompanhamento de sinistro registrado |
| `Renewal` | `insurance` | Renovação | Processo de renovação periódica de apólice |
| `Endorsement` | `insurance` | Endosso | Modificação ou aditivo contratual de apólice existente |
| `Pipeline` | `crm` | Funil / Pipeline | Pipeline de vendas e oportunidades da corretora |
| `PipelineStage` | `crm` | Etapa do Funil | Etapa de um pipeline comercial (ex.: Primeiro Contato, Cotação) |
| `Negotiation` | `crm` | Negociação / Oportunidade | Card de oportunidade comercial no CRM |
| `NegotiationMovement` | `crm` | Movimentação | Log de auditoria da movimentação de stages de um card |
| `Agent` | `commissions` | Agente | Agência ou parceiro intermediário de vendas |
| `Producer` | `commissions` | Produtor | Corretor ou vendedor de campo |
| `CommissionRule` | `commissions` | Regra de Comissão | Tabela percentual de repasse configurada |
| `Commission` | `commissions` | Comissão | Registro de comissão gerada por apólice |
| `CommissionSettlement` | `commissions` | Repasse / Fechamento | Lote de liquidação financeira de comissões |
| `Attachment` | `files` | Anexo / Arquivo | Documento anexado com armazenamento protegido |
| `ReportJob` | `reports` | Job de Relatório | Execução de exportação de dados em lote (PDF/CSV) |
| `Notification` | `notifications` | Notificação | Alerta interno ao usuário sobre eventos do sistema |
| `AIConversation` | `ai` | Conversa de IA | Sessão persistida de chat com assistente inteligente |
| `AIMessage` | `ai` | Mensagem de IA | Registro individual de mensagem (usuário ou assistente) |
| `AISummary` | `ai` | Resumo de IA | Síntese textual gerada por LLM para cliente/apólice |

---

## 4. Convenções de Nomes em Banco de Dados

- **Tabelas:** `<app_label>_<modelname_plural_or_singular>` geradas pelo Django (ex.: `insurance_proposal`, `tenants_tenant`).
- **Chaves Primárias:** `id = models.BigAutoField(primary_key=True)` (ou `UUIDField` quando aplicável).
- **Chaves Estrangeiras:** Nome singular da entidade em caixa baixa (ex.: `tenant`, `client`, `insurer`, `policy`, `producer`).
- **Timestamps:** Obrigatoriamente `created_at` e `updated_at` com `auto_now_add=True` e `auto_now=True`.
- **Valores Monetários:** `models.DecimalField(max_digits=12, decimal_places=2)`. Nunca utilizar `FloatField` para moedas ou valores segurados.
- **Percentuais:** `models.DecimalField(max_digits=5, decimal_places=2)`.
