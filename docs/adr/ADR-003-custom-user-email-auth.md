# ADR-003: Custom User Model com Autenticação por Email

## Status
Aceito

## Contexto
O modelo de usuário padrão do Django depende de `username`, o que não é natural em sistemas SaaS modernos B2B, onde o email corporativo é o identificador único e universal do usuário. Adicionalmente, em um sistema multi-tenant, o usuário pode eventualmente pertencer a mais de uma corretora com papéis distintos.

## Decisão
1. Implementar `CustomUser` no app `accounts`, herdando de `AbstractBaseUser` e `PermissionsMixin`.
2. Definir o campo `email` como `USERNAME_FIELD`, único globalmente, obrigatório e normalizado.
3. Desacoplar o vínculo de tenant do modelo de usuário, transferindo-o para a entidade associativa `TenantMembership` no app `tenants`.

## Consequências
### Positivas
- Login nativo e limpo por email.
- Flexibilidade arquitetural: o mesmo usuário pode atuar em múltiplos tenants sem duplicação de conta.
- Total compatibilidade com o ecossistema de autenticação e permissions nativo do Django.

### Negativas
- Necessidade de definir `AUTH_USER_MODEL = 'accounts.CustomUser'` antes da primeira migration do projeto.

## Rastreabilidade no PRD
- Seção 10 (RF-01)
- Seção 18.1, 18.2 (Autenticação e autorização)
- Seção 56 (ADR-003)
