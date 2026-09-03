# Relatório de Validação de Disponibilidade do Design System — SCSI

**Data da Validação:** 02 de Setembro de 2026  
**Status:**  Validado e Aprovado para Implementação  
**Arquivo Fonte de Verdade:** `design_system/design-system.html`  
**Referência Adicional:** `design_system/refs/industrialoperationssaas/`

---

## 1. Objetivo da Validação

Conforme determinado no `PRD.md` (Seções 1.3, 36 e Checklist da Sprint 0), o arquivo `design_system/design-system.html` constitui a **fonte única de verdade visual e de interface** para o SCSI. Nenhuma cor, tipografia, espaçamento, sombra ou componente deve ser arbitrariamente inventado sem respaldo neste sistema de design.

Esta validação técnica atesta a presença, integridade e especificação de todos os componentes de interface necessários para suportar as sprints subsequentes.

---

## 2. Inventário de Arquivos e Integridade

| Caminho do Arquivo | Tamanho | Status | Finalidade |
|---|---:|:---:|---|
| `design_system/design-system.html` | 66.381 bytes | Íntegro | Documentação viva de componentes, tokens e telas |
| `design_system/refs/industrialoperationssaas/index.html` | 137.626 bytes | Íntegro | Template base de referência visual e landing page |
| `design_system/refs/industrialoperationssaas/index-Bp88t92M.css` | 536.192 bytes | Íntegro | Compilado Tailwind CSS com utilitários customizados |
| `design_system/refs/industrialoperationssaas/index-CkOaPDnt.js` | 1.371.928 bytes | Íntegro | Bundle interativo de referência |
| `design_system/refs/industrialoperationssaas/iconify-icon.min.js` | 23.739 bytes | Íntegro | Runtime local para ícones da biblioteca Solar |
| `design_system/refs/industrialoperationssaas/css2` | 12.355 bytes | Íntegro | Definições de fonte Google Fonts Inter |

---

## 3. Catálogo de Tokens e Especificações Visuais

### 3.1 Cores e Superfícies

| Nome do Token | Valor Hex / CSS | Utilização no SCSI |
|---|---|---|
| **Page Background** | `#F7F7F5` | Fundo padrão de todas as páginas internas da aplicação |
| **Hero / Accent BG** | `#E9EEF3` | Fundo de banners, hero da landing page e seções de destaque |
| **Surface Card** | `#FFFFFF` | Fundo de cartões, painéis, tabelas e modais |
| **Table Header BG** | `#F9FAFB` | Cabeçalhos de tabelas e áreas secundárias sutis |
| **Primary Text** | `#0E0E0E` | Títulos, textos principais, botões primários escuros |
| **Secondary Text** | `#6B7280` | Subtítulos, metadados, labels e dicas contextuais |
| **Primary Accent** | `#166534` | Verde esmeralda para CTAs de conversão, propostas ganhas e apólices |
| **Error / Danger** | `#D64545` | Sinistros, cancelamentos, alertas de erro e ações destrutivas |
| **Info / Pending** | `#4A90E2` | Propostas em análise, tarefas em andamento e notas informativas |
| **Muted Neutral** | `rgba(0,0,0,0.05)` | Badges neutros, divisores secundários |
| **Post-it Yellow** | `#FFF9C4` | Destaques de notas e anotações contextuais |

### 3.2 Tipografia e Espaçamento
- **Família Tipográfica:** `'Inter', sans-serif` com letter-spacing `-0.01em`.
- **Hierarquia de Títulos:**
  - Hero Title: `text-5xl md:text-7xl font-medium tracking-tight leading-[1.05]`
  - Section Heading (L): `text-4xl md:text-5xl font-medium tracking-tight`
  - Section Heading (M): `text-2xl md:text-3xl font-medium tracking-tight`
  - Card Title: `text-lg font-medium text-[#0E0E0E]`
  - Labels: `text-xs font-medium text-[#6B7280] uppercase tracking-wider`
- **Raios de Borda (Border Radius):**
  - Cards e Modais: `rounded-[14px]`
  - Botões e Inputs: `rounded-[10px]`
  - Badges e Tags: `rounded-[6px]`
- **Sombras e Bordas:**
  - `card-border`: `1px solid rgba(0,0,0,0.06)`
  - `card-shadow`: `box-shadow: 0 10px 30px rgba(0,0,0,0.06)`
  - `shadow-sm` e `shadow-md` para elementos flutuantes e dropdowns

### 3.3 Ícones e Bibliotecas
- **Pacote de Ícones:** Coleção **Solar Linear Icons** via web component `<iconify-icon icon="solar:...">`.
- **Ícones Chave Mapeados:**
  - Seguros / Apólices: `solar:shield-check-linear`, `solar:document-text-linear`
  - Clientes / CRM: `solar:users-group-rounded-linear`, `solar:chat-round-dots-linear`
  - Financeiro / Comissões: `solar:wallet-money-linear`, `solar:chart-2-linear`
  - Ações / Sistema: `solar:arrow-right-linear`, `solar:settings-linear`, `solar:eye-linear`

---

## 4. Componentes Disponíveis e Mapeamento para os Templates Django

1. **Application Shell (`#shell`):**
   - Base para a landing page institucional e o template mestre da aplicação (`templates/base.html`).
   - Topbar com logo, identificação do tenant ativo, menu de navegação e avatar de usuário.
2. **Cards e Painéis de Métricas (`#cards`):**
   - Mapeamento direto para os KPIs do Dashboard (Sprint 10) e resumos de apólices e clientes.
3. **Tabelas de Dados (`#tables`):**
   - Padrão para listagens paginadas de Clientes, Propostas, Apólices, Sinistros e Comissões.
   - Inclui linhas zebra sutis, hover suave e células de status com badges semânticos.
4. **Badges de Estado (`#badges`):**
   - Utilizados para status de proposta (Rascunho, Enviada, Aprovada, Recusada, Emitida), status de sinistro e status de repasse.
5. **Alertas e Notificações (`#alerts`):**
   - Estilização de mensagens de feedback do Django (`django.contrib.messages`).
6. **Layouts de Grade e Kanban (`#layouts`):**
   - Estrutura de colunas com drag-and-drop para o Kanban do CRM (Sprint 6).

---

## 5. Conclusão da Validação

O Design System está **100% disponível no repositório**, tecnicamente documentado e pronto para orientar a construção dos templates HTML a partir da Sprint 1.
