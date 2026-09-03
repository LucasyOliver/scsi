# SCSI — Sistema de Gestão para Corretora de Seguros Inteligente

Bem-vindo à documentação oficial do **SCSI (Sistema de Gestão para Corretora de Seguros Inteligente)**.

O SCSI é uma plataforma web multi-tenant moderna projetada para centralizar a operação completa de corretoras de seguros: cadastros, propostas, apólices, itens cobertos, coberturas, sinistros, CRM comercial, comissões, repasses, arquivos confidenciais protegidos, relatórios gerenciais e inteligência artificial integrada (resumos e chat com streaming).

---

## 📚 Documentação do Projeto

### 1. Fundação e Decisões (Sprint 0)
- **[Arquitetura do Sistema](architecture.md):** Topologia de contêineres, isolamento multi-tenant em 5 camadas, subsistema de IA e redes Swarm.
- **[Convenções de Desenvolvimento](conventions.md):** Padrões de código, PEP 8, aspas simples, arquitetura de services, transações e regras de segurança.
- **[Glossário de Domínio e Nomenclatura](naming_and_domain.md):** Desambiguação de conceitos entre Tenant, Autenticação e Domínio de Seguros.
- **[Matriz de Permissões (RBAC)](permissions_matrix.md):** Governança de acesso por papéis (`OWNER`, `MANAGER`, `ADMIN`, `AGENT`, `PRODUCER`, `OPERATIONAL`) e escopos.
- **[Validação do Design System](design_system_validation.md):** Inventário de componentes, tokens de cor, tipografia e compatibilidade com `design_system/design-system.html`.
- **[Registro de ADRs (Decisões Arquiteturais)](adr/index.md):** Registro das 14 decisões arquiteturais fundamentais adotadas no projeto.

### 2. Especificação Mestre
- **[PRD Completo](../PRD.md):** Documento de Requisitos de Produto, contendo regras de negócio detalhadas, casos de uso, infraestrutura e critérios de aceite.

---

## 🛠️ Stack Tecnológica

| Componente | Tecnologia | Papel no SCSI |
|---|---|---|
| **Linguagem** | Python 3.13+ | Backend e automações |
| **Framework Web** | Django 6+ | Server-rendered CBVs, ORM, Auth e Admin |
| **Banco de Dados** | PostgreSQL 16+ | Shared Database / Shared Schema |
| **Broker de Tarefas** | RabbitMQ 3.x | Mensageria assíncrona AMQP para Celery |
| **Cache & Result Backend**| Redis 7.x | Cache de aplicação e resultados do Celery |
| **Worker / Beat** | Celery 5.4+ | Processamento assíncrono e agendamentos |
| **Inteligência Artificial**| OpenAI GPT-5.5-mini | Resumos analíticos e chat interativo |
| **Orquestração de IA** | LangChain 1.x + LangGraph | Fluxos agentic e tools controladas |
| **Documentação** | MkDocs + Material + Mermaid| Documentação técnica estática |
| **Reverse Proxy & TLS** | Traefik v3 + Let's Encrypt | Roteamento e certificados wildcard via DNS-01 Cloudflare |
| **Orquestração de Prod** | Docker Swarm | Gerenciamento de serviços em VPS Ubuntu |
| **Design System** | Tailwind CSS + Inter Font | Interface visual inspirada no ConcreteOS |
