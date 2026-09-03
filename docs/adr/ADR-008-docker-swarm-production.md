# ADR-008: Produção em Ubuntu VPS com Docker Swarm

## Status
Aceito

## Contexto
A arquitetura de produção do SCSI deve operar de forma enxuta, confiável e com baixo custo de manutenção em uma única VPS Ubuntu (ou pequeno cluster), sem exigir o custo operacional e a complexidade desproporcional do Kubernetes (expressamente vetado no PRD).

## Decisão
Adotar o **Docker Swarm** em modo mononó/pequeno cluster gerenciado via `stack.yml` como orquestrador oficial de produção.
- Utilização de redes overlay dedicadas (`traefik_public`, `scsi_v1_internal`, `scsi_v1_egress`).
- Deploy com estratégia de atualização `order: start-first`, assegurando zero-downtime em releases.
- Configuração de limites de CPU e memória (`resources.limits`) e políticas de reinício automático (`restart_policy`).
- Gestão de segredos de produção via Docker Secrets nativos.

## Consequências
### Positivas
- Solução simples, estável e reprodutível que elimina complexidades do ecossistema k8s.
- Orquestração nativa do Docker Engine já instalado na VPS.
- Suporte a rollback automático em falha de healthcheck durante atualizações.

### Negativas
- Menor ecossistema de add-ons de terceiros em comparação com Kubernetes, perfeitamente aceitável para o escopo do projeto.

## Rastreabilidade no PRD
- Seção 6 (Não objetivos)
- Seção 26 (Arquitetura Docker Swarm)
- Seção 46 (Deploy Ubuntu VPS + Swarm)
- Seção 56 (ADR-008)
