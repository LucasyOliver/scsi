# ADR-007: Storage Protegido com Download Autorizado

## Status
Aceito

## Contexto
O SCSI armazena apólices, vistorias, propostas assinadas, relatórios de sinistros e documentos fiscais de clientes. Servir a pasta `/media/` estaticamente via Nginx ou Traefik expõe os arquivos por enumeração de URLs diretas, violando LGPD e o isolamento entre corretoras.

## Decisão
Nenhum arquivo de mídia será acessível publicamente via URL estática direta.
- Todo acesso a documentos protegidos é intermediado por uma view autorizada no app `files` (`/files/download/<uuid>/`).
- A view autentica o usuário, valida a associação ao tenant do arquivo e verifica a permissão específica de visualização/download do objeto associado.
- Os arquivos físicos são gravados com nomes hash/UUID em volume privado do container, prevenindo directory traversal.

## Consequências
### Positivas
- Segurança absoluta dos arquivos de apólices e sinistros contra acessos externos não autenticados.
- Trilha de auditoria para visualizações e downloads de documentos sensíveis.

### Negativas
- Pequeno consumo de recursos da aplicação Django para despachar arquivos autorizados.

## Rastreabilidade no PRD
- Seção 10 (RF-20)
- Seção 38 (Arquivos/media)
- Seção 56 (ADR-007)
