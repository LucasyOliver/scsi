# Registro de Decisões Arquiteturais (ADRs) — SCSI

Este diretório contém o registro formal de todas as decisões arquiteturais fundamentais adotadas no projeto **Sistema de Gestão para Corretora de Seguros Inteligente (SCSI)**, espelhando e detalhando a Seção 56 do `PRD.md`.

## Catálogo de Decisões

| ID | Título | Status | Contexto / Escopo |
|---|---|---|---|
| [ADR-001](ADR-001-shared-database-shared-schema.md) | Shared Database / Shared Schema | Aceito | Multi-tenancy |
| [ADR-002](ADR-002-tenant-enforcement-layers.md) | TenantMiddleware + Scoped QuerySets + Services | Aceito | Isolamento e Segurança |
| [ADR-003](ADR-003-custom-user-email-auth.md) | Custom User por Email no app `accounts` | Aceito | Autenticação |
| [ADR-004](ADR-004-server-rendered-django-cbv.md) | Aplicação Web Server-Rendered com Django CBVs | Aceito | Frontend / UI |
| [ADR-005](ADR-005-celery-rabbitmq-redis.md) | Celery com RabbitMQ (Broker) e Redis (Backend/Cache) | Aceito | Processamento Assíncrono |
| [ADR-006](ADR-006-ai-tools-via-services.md) | Tools de IA exclusivamente via Camada de Serviços | Aceito | Segurança de IA |
| [ADR-007](ADR-007-protected-media-storage.md) | Storage Protegido com Download Autorizado | Aceito | Mídia e Documentos |
| [ADR-008](ADR-008-docker-swarm-production.md) | Produção em Ubuntu VPS com Docker Swarm | Aceito | Infraestrutura |
| [ADR-009](ADR-009-traefik-dns01-cloudflare.md) | Traefik com Wildcard TLS via Let's Encrypt e DNS-01 | Aceito | Roteamento e Certificados |
| [ADR-010](ADR-010-postgresql-advisory-lock-migrations.md) | Advisory Lock no PostgreSQL para Migrations | Aceito | Startup e Concorrência |
| [ADR-011](ADR-011-single-settings-file.md) | Arquivo Único de Configurações (`settings.py`) | Aceito | Configuração e Ambiente |
| [ADR-012](ADR-012-manual-acceptance-criteria-mvp.md) | Validação Manual e Critérios de Aceite no MVP | Aceito | Qualidade e Testes |
| [ADR-013](ADR-013-http-streaming-ai-chat.md) | Streaming de Chat de IA via HTTP Streaming | Aceito | Chat em Tempo Real |
| [ADR-014](ADR-014-named-docker-volume-media.md) | Armazenamento de Arquivos em Volume Nomeado Docker | Aceito | Persistência de Mídia |

---

## Estrutura Padrão das ADRs

Cada documento segue a estrutura:
1. **Status:** Status da decisão (Proposto, Aceito, Obsoleto, Substituído).
2. **Contexto:** Cenário de negócio e requisitos técnicos que motivaram a decisão.
3. **Decisão:** O que foi decidido de forma inequívoca.
4. **Consequências:** Benefícios obtidos, desvantagens assumidas e mitigações aplicadas.
5. **Rastreabilidade no PRD:** Mapeamento com seções correspondentes do documento mestre.
