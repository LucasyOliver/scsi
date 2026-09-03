# ADR-009: Traefik com Wildcard TLS via Let's Encrypt e Desafio DNS-01 Cloudflare

## Status
Aceito

## Contexto
A aplicação operará sob o domínio de produção `scsi.digital` e suportará roteamento flexível. Certificados TLS precisam ser gerados automaticamente sem expor portas extras e suportando subdomínios wildcard (`*.scsi.digital`). O desafio HTTP-01 tradicional não suporta geração de certificados wildcard do Let's Encrypt.

## Decisão
Adotar o **Traefik v3** como reverse proxy de borda e load balancer de produção:
- Geração automática de certificados TLS wildcard utilizando o **desafio ACME DNS-01** integrado ao Cloudflare.
- O token da API Cloudflare (`CLOUDFLARE_DNS_API_TOKEN`) terá permissões estritamente restritas a editar registros DNS da zona `scsi.digital`, sendo injetado no Traefik exclusivamente via Docker Secret (`/run/secrets/CLOUDFLARE_DNS_API_TOKEN`).
- O serviço Traefik conectará exclusivamente à rede pública `traefik_public` e à rede de saída `scsi_v1_egress` para comunicação com os servidores ACME.

## Consequências
### Positivas
- Certificados wildcard renovados automaticamente sem necessidade de scripts cron externos.
- Nenhuma porta sensível exposta diretamente na internet além de 80 e 443.
- Isolamento total entre o tráfego externo e os serviços de backend (banco, broker e cache).

### Negativas
- Dependência do token de API e zona DNS no Cloudflare.

## Rastreabilidade no PRD
- Seção 28 (Traefik e TLS wildcard)
- Seção 48 (Gestão de certificados)
- Seção 56 (ADR-009)
