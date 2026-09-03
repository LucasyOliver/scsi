# Matriz de Tenant e Permissões de Acesso (RBAC) — SCSI

Este documento define de forma exaustiva a governança de acesso, os níveis de escopo e a matriz de controle de permissões por papel (Role-Based Access Control) do **Sistema de Gestão para Corretora de Seguros Inteligente (SCSI)**, em conformidade com as Seções 7, 17 e 18 do `PRD.md`.

---

## 1. Princípios de Autorização e Escopos

A autorização no SCSI opera sob três níveis de escopo cumulativos:

1. **Escopo Global (System-level):**
   - Restrito a operadores técnicos de infraestrutura (`is_superuser=True`).
   - Acesso restrito ao Django Admin técnico e ao monitoramento do Celery (`dj-celery-panel`).
   - **Regra:** Administradores globais não devem contornar as regras de tenant no uso das interfaces da aplicação.

2. **Escopo de Tenant (Brokerage-level):**
   - O usuário autenticado só visualiza e manipula dados do tenant associado à sua sessão ativa via `TenantMembership`.
   - Nenhuma requisição pode cruzar a barreira de dados entre corretoras distintas.

3. **Escopo de Objeto (Object/Ownership-level):**
   - Dentro de um mesmo tenant, certos papéis (especialmente `AGENT` e `PRODUCER`) possuem visibilidade restrita apenas aos seus clientes, negociações, propostas e comissões atribuídas.

---

## 2. Papéis do Sistema (`TenantMembership.role`)

| Papel | Código | Descrição e Responsabilidade |
|---|---|---|
| **Proprietário** | `OWNER` | Dono ou sócio da corretora. Acesso total e irrestrito a todos os módulos, configurações da corretora, gestão financeira, faturamento e usuários do tenant. |
| **Gerente** | `MANAGER` | Gestão executiva e operacional da corretora. Visão global de todas as carteiras do tenant, aprovação de apólices e comissões, relatórios executivos e supervisão de equipe. |
| **Administrador** | `ADMIN` | Administração técnica e cadastral da corretora. Configuração de parâmetros, seguradoras, ramos, regras de comissão, pipelines do CRM e convite de membros. |
| **Agente** | `AGENT` | Parceiro comercial intermediário ou supervisor de rede. Acessa clientes, propostas e comissões da sua equipe subordinada de produtores e sua produção direta. |
| **Produtor** | `PRODUCER` | Corretor final de vendas. Acessa exclusivamente seus próprios clientes, propostas, apólices, sinistros sob sua responsabilidade, pipeline pessoal e comissões próprias. |
| **Operacional** | `OPERATIONAL` | Usuário de backoffice da corretora. Executa tarefas de cadastro de clientes, emissão de propostas, apólices, sinistros e upload de arquivos para qualquer carteira, sem acesso à gestão de comissões/financeiro global. |

---

## 3. Matriz Completa de Permissões por Entidade e Ação

**Legenda:**
- `Total`: Acesso a todos os registros da entidade dentro do tenant ativo.
- `Próprio`: Acesso estritamente aos registros vinculados ao próprio usuário ou sua hierarquia comercial (escopo de objeto).
- `Somente Leitura`: Acesso apenas para consulta e visualização de detalhes.
- `Negado`: Operação bloqueada (HTTP 403 Forbidden ou não renderizada na UI).

### 3.1 Administração e Configurações

| Entidade / Recurso | Ação | OWNER | MANAGER | ADMIN | AGENT | PRODUCER | OPERATIONAL |
|---|---|:---:|:---:|:---:|:---:|:---:|:---:|
| **Dados do Tenant** | Visualizar dados da corretora | Sim | Sim | Sim | Negado | Negado | Negado |
| | Editar dados fiscais / CNPJ | Sim | Negado | Negado | Negado | Negado | Negado |
| **Gestão de Usuários** | Listar membros do tenant | Sim | Sim | Sim | Negado | Negado | Negado |
| (`TenantMembership`) | Convidar / Cadastrar membro | Sim | Negado | Sim | Negado | Negado | Negado |
| | Alterar papel / Desativar membro | Sim | Negado | Negado | Negado | Negado | Negado |

### 3.2 Cadastros Base

| Entidade / Recurso | Ação | OWNER | MANAGER | ADMIN | AGENT | PRODUCER | OPERATIONAL |
|---|---|:---:|:---:|:---:|:---:|:---:|:---:|
| **Clientes** (`Client`) | Listar / Pesquisar | Total | Total | Total | Próprio | Próprio | Total |
| | Ver detalhes | Total | Total | Total | Próprio | Próprio | Total |
| | Criar novo cliente | Sim | Sim | Sim | Sim | Sim | Sim |
| | Editar cliente | Total | Total | Total | Próprio | Próprio | Total |
| | Excluir cliente | Sim | Sim | Sim | Negado | Negado | Negado |
| **Seguradoras** (`Insurer`) | Listar / Ver detalhes | Total | Total | Total | Total | Total | Total |
| | Criar / Editar / Desativar | Sim | Sim | Sim | Negado | Negado | Negado |
| **Ramos** (`InsuranceBranch`) | Listar / Ver detalhes | Total | Total | Total | Total | Total | Total |
| | Criar / Editar / Desativar | Sim | Sim | Sim | Negado | Negado | Negado |

### 3.3 Operação de Seguros (Propostas, Apólices e Sinistros)

| Entidade / Recurso | Ação | OWNER | MANAGER | ADMIN | AGENT | PRODUCER | OPERATIONAL |
|---|---|:---:|:---:|:---:|:---:|:---:|:---:|
| **Propostas** (`Proposal`) | Listar / Ver detalhes | Total | Total | Total | Próprio | Próprio | Total |
| | Criar proposta | Sim | Sim | Sim | Sim | Sim | Sim |
| | Editar proposta em rascunho | Total | Total | Total | Próprio | Próprio | Total |
| | Ação: Converter em Apólice | Total | Total | Total | Negado | Negado | Total |
| | Cancelar / Rejeitar proposta | Total | Total | Total | Próprio | Próprio | Total |
| **Apólices** (`Policy`) | Listar / Ver detalhes | Total | Total | Total | Próprio | Próprio | Total |
| | Editar apólice ativa | Total | Total | Total | Negado | Negado | Total |
| | Gerar endosso (`Endorsement`) | Total | Total | Total | Negado | Negado | Total |
| | Gerar renovação (`Renewal`) | Total | Total | Total | Próprio | Próprio | Total |
| **Itens e Coberturas** | Gerenciar itens e coberturas | Total | Total | Total | Próprio | Próprio | Total |
| **Sinistros** (`Claim`) | Listar / Ver detalhes | Total | Total | Total | Próprio | Próprio | Total |
| | Registrar novo sinistro | Sim | Sim | Sim | Sim | Sim | Sim |
| | Atualizar andamento/status | Total | Total | Total | Negado | Negado | Total |
| | Encerrar sinistro | Total | Total | Total | Negado | Negado | Negado |

### 3.4 CRM e Pipeline Comercial

| Entidade / Recurso | Ação | OWNER | MANAGER | ADMIN | AGENT | PRODUCER | OPERATIONAL |
|---|---|:---:|:---:|:---:|:---:|:---:|:---:|
| **Pipelines e Stages** | Configurar funil e etapas | Sim | Sim | Sim | Negado | Negado | Negado |
| **Negociações** (`Negotiation`) | Visualizar Grid / Kanban | Total | Total | Total | Próprio | Próprio | Total |
| | Criar oportunidade | Sim | Sim | Sim | Sim | Sim | Sim |
| | Mover card entre stages | Total | Total | Total | Próprio | Próprio | Total |
| | Ganhar / Perder negociação | Total | Total | Total | Próprio | Próprio | Total |
| | Ver histórico de movimentos | Total | Total | Total | Próprio | Próprio | Total |

### 3.5 Comercial, Agentes e Comissões

| Entidade / Recurso | Ação | OWNER | MANAGER | ADMIN | AGENT | PRODUCER | OPERATIONAL |
|---|---|:---:|:---:|:---:|:---:|:---:|:---:|
| **Cadastro Agente / Produtor** | Listar / Ver perfil | Total | Total | Total | Próprio | Próprio | Negado |
| | Criar / Editar vínculo | Sim | Sim | Sim | Negado | Negado | Negado |
| **Regras de Comissão** | Gerenciar tabelas e regras | Sim | Sim | Sim | Negado | Negado | Negado |
| **Comissões** (`Commission`) | Visualizar comissões | Total | Total | Total | Próprio | Próprio | Negado |
| | Recalcular / Ajustar valores | Sim | Sim | Negado | Negado | Negado | Negado |
| | Aprovar comissão | Sim | Sim | Negado | Negado | Negado | Negado |
| **Repasses** (`CommissionSettlement`)| Gerar lote de repasse | Sim | Sim | Negado | Negado | Negado | Negado |
| | Confirmar pagamento do repasse | Sim | Negado | Negado | Negado | Negado | Negado |
| | Visualizar extrato de repasse | Total | Total | Negado | Próprio | Próprio | Negado |

### 3.6 Arquivos e Documentos Anexados (`Attachment`)

| Entidade / Recurso | Ação | OWNER | MANAGER | ADMIN | AGENT | PRODUCER | OPERATIONAL |
|---|---|:---:|:---:|:---:|:---:|:---:|:---:|
| **Anexos** | Fazer upload de documento | Sim | Sim | Sim | Sim (Próprio) | Sim (Próprio)| Sim |
| | Baixar arquivo autorizado | Total | Total | Total | Próprio | Próprio | Total |
| | Excluir anexo | Total | Total | Total | Negado | Negado | Negado |

### 3.7 Relatórios, Dashboard e Inteligência Artificial

| Entidade / Recurso | Ação | OWNER | MANAGER | ADMIN | AGENT | PRODUCER | OPERATIONAL |
|---|---|:---:|:---:|:---:|:---:|:---:|:---:|
| **Dashboard Principal** | Métricas gerais do tenant | Total | Total | Total | Negado | Negado | Negado |
| | Métricas de produção pessoal | Total | Total | Total | Próprio | Próprio | Negado |
| **Relatórios e Exports** | Disparar exportação CSV/PDF | Total | Total | Total | Próprio | Próprio | Negado |
| | Baixar relatório gerado | Total | Total | Total | Próprio | Próprio | Negado |
| **IA — Resumos Automáticos**| Solicitar resumo de apólice/cliente | Sim | Sim | Sim | Sim (Próprio) | Sim (Próprio)| Sim |
| **IA — Chat do SCSI** | Interagir com assistente de IA | Total | Total | Total | Próprio | Próprio | Total |
| **Notificações** | Ver e marcar como lidas | Próprio | Próprio | Próprio | Próprio | Próprio | Próprio |

---

## 4. Regras de Enforcement na Aplicação

1. **Camada de View:**
   - Mixins do Django (ex.: `TenantRequiredMixin`, `RoleRequiredMixin([role1, role2])`, `OwnerOnlyMixin`) asseguram a triagem imediata na entrada HTTP.
   - Requisições sem autorização retornam `403 Forbidden` ou `404 Not Found` (quando a revelação da existência do ID puder expor metadados de outro tenant).

2. **Camada de QuerySet / Service:**
   - Para papéis com escopo de objeto (`AGENT`, `PRODUCER`), os métodos de serviço e managers aplicam restrições adicionais automaticamente:
     ```python
     qs = Client.objects.for_tenant(tenant)
     if membership.role == TenantMembershipRole.PRODUCER:
         qs = qs.filter(producer=membership.producer_profile)
     elif membership.role == TenantMembershipRole.AGENT:
         qs = qs.filter(producer__agent=membership.agent_profile)
     ```

3. **Camada de Tools de IA:**
   - As tools de LangChain recebem tanto o `tenant_id` quanto o `membership.role` e perfil do usuário autenticado, aplicando exatamente o mesmo filtro de escopo antes de enviar o contexto ao modelo de linguagem.
