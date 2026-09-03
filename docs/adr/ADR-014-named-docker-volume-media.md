# ADR-014: Armazenamento de Arquivos em Volume Nomeado Docker no MVP

## Status
Aceito

## Contexto
O armazenamento de mídias e documentos anexados (apólices, vistorias, propostas) poderia ser direcionado a soluções externas de Object Storage (como AWS S3 ou Cloudflare R2). No entanto, o escopo do MVP exige operação autocontida em uma VPS única e redução de custos e dependências externas na fase inicial.

## Decisão
Utilizar um **Volume Nomeado do Docker** (`media_data`) montado no container da aplicação Django para persistência de todos os uploads e anexos:
- Backup garantido por scripts automatizados periódicos com snapshots tar.gz criptografados (`scripts/backup.sh`).
- Isolamento lógico e hierarquia de diretórios por tenant no filesystem: `media/tenants/<tenant_id>/<resource>/<uuid>.<ext>`.
- A arquitetura da camada de serviço de arquivos abstrai o storage físico, facilitando a migração futura para S3/R2 sem impacto nas regras de negócio.

## Consequências
### Positivas
- Zero custos adicionais com provedores terceiros de storage no lançamento.
- Configuração local e em produção idêntica, simplificando os ambientes.

### Negativas
- Limite de capacidade atrelado ao volume de disco da VPS contratada, exigindo monitoramento contínuo de espaço em disco.

## Rastreabilidade no PRD
- Seção 8 (Premissa 4)
- Seção 32 (Persistência e volumes)
- Seção 38 (Arquivos/media)
- Seção 56 (ADR-014)
