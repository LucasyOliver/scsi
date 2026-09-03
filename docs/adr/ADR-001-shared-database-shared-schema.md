# ADR-001: Shared Database / Shared Schema

## Status
Aceito (Mandatório pelo PRD)

## Contexto
O SCSI é uma plataforma SaaS multi-tenant para corretoras de seguros. A arquitetura de dados precisa balancear simplicidade operacional, facilidade de migração, custos de infraestrutura e isolamento estrito de dados entre diferentes empresas contratantes.

Modelos de banco de dados separado por tenant ou schema PostgreSQL por tenant aumentam exponencialmente a complexidade das rotinas de migração, backup, pooling de conexões e monitoramento, sendo expressamente descartados no PRD (Seções 6 e 17.1).

## Decisão
Adotar o modelo de **Shared Database / Shared Schema** no PostgreSQL para todos os tenants.
- Uma única base de dados relacional e um único schema (`public`).
- Todas as tabelas de entidades de negócio possuem a coluna `tenant_id` (chave estrangeira referenciando `tenants_tenant`).
- O isolamento entre corretoras é garantido logicamente pela aplicação em múltiplas camadas de defesa.

## Consequências
### Positivas
- Operação de infraestrutura simples com um único banco de dados PostgreSQL.
- Migrations lineares e unificadas executadas em uma única transação sem orquestração de schemas múltiplos.
- Menor consumo de conexões e memória na VPS única.

### Negativas e Riscos
- Risco de vazamento de dados caso uma consulta não filtre adequadamente por tenant.
- Possível impacto de performance de um tenant intensivo sobre os demais (noisy neighbor).

### Mitigações
- Implementação de defesa em 5 camadas (Middleware, Permissions, Scoped QuerySets, Services, AI Tools).
- Índices compostos `(tenant, ...)` em tabelas de grande volumetria.
- Proibição estrita de buscas cegas como `Model.objects.get(pk=id)`.

## Rastreabilidade no PRD
- Seção 2 (Sumário Executivo)
- Seção 6 (Não objetivos)
- Seção 17.1 (Estratégia multi-tenant)
- Seção 56 (ADR-001)
