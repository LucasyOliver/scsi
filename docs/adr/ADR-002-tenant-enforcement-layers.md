# ADR-002: TenantMiddleware + Scoped QuerySets + Services (Defesa em Profundidade)

## Status
Aceito

## Contexto
Em arquitetura shared database/shared schema, uma falha pontual em uma query pode expor dados confidenciais de seguros e clientes entre concorrentes. Confiar exclusivamente no middleware ou apenas no desenvolvedor lembrando de adicionar filtros manuais é comprovadamente insuficiente.

## Decisão
Implementar uma política de **Defesa em Profundidade em Múltiplas Camadas**:
1. **Camada 1 — TenantMiddleware:** Resolve o tenant ativo a partir do usuário autenticado e da associação ativa em `TenantMembership`, injetando `request.tenant` de forma imutável durante o ciclo de vida da requisição.
2. **Camada 2 — Permissões de Tenant:** `TenantAccessPermission` valida se o usuário possui membership ativa e permissão necessária para o recurso solicitado.
3. **Camada 3 — Managers e QuerySets Customizados:** `TenantQuerySet` com método `.for_tenant(tenant)` como padrão de busca em todos os models de negócio.
4. **Camada 4 — Camada de Serviços:** Funções e classes em `services.py` recebem obrigatoriamente a instância de `tenant` validada para qualquer operação de criação, alteração ou exclusão.
5. **Camada 5 — Tasks Celery e Tools de IA:** Tasks em background e ferramentas de agentes de IA recebem `tenant_id` e executam autorização e scoping estrito antes de qualquer query.

## Consequências
### Positivas
- Redundância de segurança: mesmo que uma camada falhe, as demais impedem o acesso indevido.
- Código padronizado e auditável.

### Negativas
- Pequeno overhead de validação em camadas.
- Necessidade de disciplina no desenvolvimento de novas views e managers.

## Rastreabilidade no PRD
- Seção 17.2, 17.3, 17.4 (Modelo multi-tenant)
- Seção 56 (ADR-002)
