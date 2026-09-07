# Traefik, TLS Wildcard e Integração Cloudflare

Este documento estabelece a arquitetura e a configuração de terminação TLS, geração de certificados wildcard e integração entre o reverse proxy **Traefik v3** e o **Cloudflare**, em estrita conformidade com as seções 28 e 48 do [PRD](PRD.md) e a [ADR-009](adr/ADR-009-traefik-dns01-cloudflare.md).

---

## 1. Visão Geral da Arquitetura TLS

O SCSI adota certificados digitais válidos emitidos pela autoridade certificadora **Let's Encrypt**, cobrindo o domínio apex (`scsi.digital`) e todos os subdomínios de corretores/tenants via wildcard (`*.scsi.digital`).

Como certificados wildcard não podem ser validados por desafios baseados em HTTP (`HTTP-01`), o Traefik utiliza o **desafio DNS-01**, interagindo programaticamente com a API DNS do Cloudflare para criar e remover registros TXT temporários `_acme-challenge.scsi.digital`.

```mermaid
sequenceDiagram
    autonumber
    actor User as Cliente / Navegador
    participant CF as Cloudflare (DNS / Proxy)
    participant TF as Traefik v3 (Swarm)
    participant LE as Let's Encrypt (ACME)
    participant App as SCSI Django App

    Note over TF,LE: Ciclo de Emissão / Renovação Wildcard (DNS-01)
    TF->>LE: 1. Solicita certificado (*.scsi.digital e scsi.digital)
    LE-->>TF: 2. Retorna desafio DNS-01 (token de validação)
    TF->>CF: 3. Insere registro TXT _acme-challenge via API Cloudflare
    TF->>LE: 4. Notifica prontidão do registro DNS
    LE->>CF: 5. Consulta e valida o registro TXT público
    LE-->>TF: 6. Emite e entrega o Certificado Wildcard TLS
    TF->>CF: 7. Exclui registro TXT temporário da zona

    Note over User,App: Requisição em Produção (HTTPS)
    User->>TF: 8. Handshake TLS (HTTPS porta 443 com SNI)
    TF-->>User: 9. Estabelece canal criptografado seguro (TLS 1.3)
    TF->>App: 10. Roteia requisição via overlay network traefik_public
    App-->>TF: 11. Resposta da aplicação
    TF-->>User: 12. Entrega resposta segura ao usuário
```

---

## 2. Requisitos Operacionais e Regras de Segurança

1. **Terminação TLS Exclusiva no Traefik:** Toda criptografia de borda é finalizada no proxy reverso Traefik. O tráfego interno trafega pela rede overlay criptografada do Swarm.
2. **Redirecionamento Automático HTTP → HTTPS:** Qualquer requisição originada na porta 80 é redirecionada com status HTTP 301 para a porta 443.
3. **Um Único Resolver ACME:** É proibido misturar `tlschallenge` e `dnschallenge` no mesmo resolver. O resolver padrão (`le-cloudflare`) opera unicamente com o desafio DNS.
4. **Token de Menor Privilégio:** O token de API do Cloudflare deve ter estritamente a permissão:
   - `Zone > DNS > Edit` na zona `scsi.digital`.
   - Nenhuma permissão administrativa de conta ou outras zonas.
5. **Injeção do Token via Docker Secret:** O token jamais é exposto em arquivos versionados ou variáveis de ambiente puras. O Traefik lê o token via `/run/secrets/CLOUDFLARE_DNS_API_TOKEN` utilizando a variável `CF_DNS_API_TOKEN_FILE`.

---

## 3. Configuração do Traefik no `stack.yml`

Abaixo está o trecho representativo do serviço Traefik configurado para emissão wildcard via Cloudflare:

```yaml
services:
  traefik:
    image: traefik:v3.1
    command:
      # Entrypoints
      - "--entrypoints.web.address=:80"
      - "--entrypoints.web.http.redirections.entrypoint.to=websecure"
      - "--entrypoints.web.http.redirections.entrypoint.scheme=https"
      - "--entrypoints.websecure.address=:443"
      
      # Provedor Docker Swarm
      - "--providers.swarm=true"
      - "--providers.swarm.exposedByDefault=false"
      - "--providers.swarm.network=traefik_public"
      
      # Certificados Let's Encrypt (DNS-01)
      - "--certificatesresolvers.le-cloudflare.acme.dnschallenge=true"
      - "--certificatesresolvers.le-cloudflare.acme.dnschallenge.provider=cloudflare"
      - "--certificatesresolvers.le-cloudflare.acme.dnschallenge.resolvers=1.1.1.1:53,8.8.8.8:53"
      - "--certificatesresolvers.le-cloudflare.acme.email=operacao@scsi.digital"
      - "--certificatesresolvers.le-cloudflare.acme.storage=/certificates/acme.json"
      
      # Confiança de Cabeçalhos Cloudflare (Trusted IPs)
      - "--entrypoints.websecure.forwardedHeaders.trustedIPs=173.245.48.0/20,103.21.244.0/22,103.22.200.0/22,103.31.4.0/22,141.101.64.0/18,108.162.192.0/18,190.93.240.0/20,188.114.96.0/20,197.234.240.0/22,198.41.128.0/17,162.158.0.0/15,104.16.0.0/13,104.24.0.0/14,172.64.0.0/13,131.0.72.0/22"
    ports:
      - target: 80
        published: 80
        mode: host
      - target: 443
        published: 443
        mode: host
    environment:
      - CF_DNS_API_TOKEN_FILE=/run/secrets/CLOUDFLARE_DNS_API_TOKEN
    secrets:
      - CLOUDFLARE_DNS_API_TOKEN
    volumes:
      - /var/run/docker.sock:/var/run/docker.sock:ro
      - traefik_certificates:/certificates
    networks:
      - traefik_public
    deploy:
      mode: replicated
      replicas: 1
      placement:
        constraints:
          - node.role == manager
```

---

## 4. Labels do Serviço Django (`app`)

Para associar a aplicação web ao roteamento com certificado wildcard, o serviço `app` define as seguintes labels no Swarm:

```yaml
deploy:
  labels:
    - "traefik.enable=true"
    - "traefik.http.routers.scsi.rule=Host(`scsi.digital`) || HostRegexp(`{subdomain:[a-z0-9-]+}.scsi.digital`)"
    - "traefik.http.routers.scsi.entrypoints=websecure"
    - "traefik.http.routers.scsi.tls=true"
    - "traefik.http.routers.scsi.tls.certresolver=le-cloudflare"
    - "traefik.http.routers.scsi.tls.domains[0].main=scsi.digital"
    - "traefik.http.routers.scsi.tls.domains[0].sans=*.scsi.digital"
    - "traefik.http.services.scsi.loadbalancer.server.port=8000"
```

---

## 5. Cloudflare Trusted IPs e Detecção Real de Origem

Para que a segurança do Django (`SECURE_PROXY_SSL_HEADER`, auditoria de logs e rate limits) obtenha o IP real do usuário final em vez do IP de proxy do Cloudflare:

1. O Traefik utiliza `entrypoints.websecure.forwardedHeaders.trustedIPs` apontando para as faixas oficiais de IP do Cloudflare (IPv4 e IPv6).
2. O Django está configurado em `config/settings.py` com:
   ```python
   SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
   USE_X_FORWARDED_HOST = True
   USE_X_FORWARDED_PORT = True
   ```
3. O CSRF do Django valida as origens confiáveis:
   ```text
   CSRF_TRUSTED_ORIGINS = https://scsi.digital,https://*.scsi.digital
   ```

---

## 6. Procedimentos de Verificação e Diagnóstico

### Inspecionar Logs ACME do Traefik
```bash
docker service logs scsi_v1_traefik | grep -i acme
```
*Saída esperada em sucesso:*
```text
level=info msg="Testing certificate renew..." providerName=le-cloudflare.acme
level=info msg="Certificates obtained successfully for domains [scsi.digital *.scsi.digital]"
```

### Validar Certificado Externamente via cURL
```bash
curl -Iv https://scsi.digital 2>&1 | grep -E "subject|issuer|expire date"
curl -Iv https://app.scsi.digital 2>&1 | grep -E "subject|issuer|expire date"
```
*Esperado:* Emissor Let's Encrypt e certificado cobrindo `CN=scsi.digital` e `SAN: *.scsi.digital`.

### Permissões do Arquivo `acme.json`
O arquivo `/certificates/acme.json` gerado pelo Traefik contém as chaves privadas dos certificados TLS e deve ter permissões estritas `600` (`-rw-------`). O Traefik recusa-se a iniciar se o arquivo tiver permissões públicas.
