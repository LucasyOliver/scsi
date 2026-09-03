# ADR-012: Validação Manual e Critérios de Aceite no MVP

## Status
Aceito

## Contexto
O PRD especifica explicitamente em seus Não-Objetivos (Seção 6 e 9) que a criação de suites de testes automatizados de unidade/integração não faz parte do escopo deste MVP. O processo de garantia da qualidade deve ser sustentado por validações manuais sistemáticas e critérios de aceite inequívocos.

## Decisão
Substituir a cobertura de testes automatizados por um protocolo rigoroso de **Validação Manual baseada em Critérios de Aceite (AC-01 a AC-17)** e checagem estrita da **Definition of Done (DoD)** ao final de cada sprint:
- Testes manuais devem cobrir cenários positivos e cenários negativos de autorização e isolamento multi-tenant.
- Roteiros de validação documentados e executáveis para cada funcionalidade entregue.
- Verificação visual obrigatória com o Design System.

## Consequências
### Positivas
- Alinhamento total com a velocidade de entrega do MVP definida no planejamento estratégico.
- Foco na implementação rápida das regras de negócio complexas do setor de seguros.

### Negativas
- Maior dependência de disciplina nos testes manuais pré-deploy.

## Rastreabilidade no PRD
- Seção 6 (Não objetivos)
- Seção 53 (Definition of Done)
- Seção 54 (Critérios de aceite AC-01 a AC-17)
- Seção 56 (ADR-012)
