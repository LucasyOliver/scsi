# Guia Prático de Troubleshooting Operacional

Este documento compila as rotinas de diagnóstico e procedimentos de resolução para as anomalias operacionais mais comuns no ambiente de produção e homologação do **SCSI**, baseado diretamente na seção 47 do [PRD](PRD.md).

---

## 1. Diagnóstico Rápido de Falhas

Ao detectar qualquer instabilidade na stack, inicie a triagem com os três comandos de diagnóstico fundamental do Swarm:

```bash
# 1. Verificar o estado geral das réplicas da stack
docker stack services scsi_v1

# 2. Inspecionar o histórico recente e erros de execução das tarefas
docker service ps scsi_v1_app --no-trunc
docker service ps scsi_v1_celery_worker --no-trunc

# 3. Consultar os logs consolidados com timestamp
docker service logs scsi_v1_app --tail 300 -t
```

---

## 2. Cenários Comuns de Falha e Resolução

### 2.1 Aplicação Web (`app`) Reiniciando em Loop (CrashLoop)

**Sintomas:**
- `docker stack services scsi_v1` exibe réplicas `0/2` ou oscilando.
- Mensagens como `task: non-zero exit (1)` ou `healthcheck failed`.

**Causas Frequentes:**
1. **Falha na Conexão com o PostgreSQL:** O banco de dados ainda não concluiu o processo de inicialização ou as credenciais no `DATABASE_URL` estão incorretas.
2. **Migrations Pendentes com Incompatibilidade de Código:** O novo código exige uma coluna que ainda não foi criada.
3. **Variável de Ambiente Obrigatória Ausente:** Uma variável necessária em `config/settings.py` (ex: `DJANGO_SECRET_KEY`) não foi informada.
4. **Healthcheck Falhando no Startup:** O endpoint `/health/` demorou mais que o `timeout` especificado para responder na inicialização a frio.

**Como Resolver:**
1. Inspecione o traceback exato nos logs:
   ```bash
   docker service logs scsi_v1_app --tail 100
   ```
2. Teste a conectividade ao PostgreSQL a partir da rede interna:
   ```bash
   docker run --rm --network scsi_v1_internal postgres:16-alpine pg_isready -h db -U scsi_user -d scsi_db
   ```
3. Se o container estiver abortando por lock de migração preso, consulte a Seção 2.6 deste guia.

---

### 2.2 Worker do Celery Não Inicia ou Não Processa Filas

**Sintomas:**
- Tarefas assíncronas (como resumos de IA e exportações de relatórios) ficam com status `PENDING` indefinidamente.
- O container `celery_worker` encerra imediatamente após o startup.

**Causas Frequentes:**
1. **Erro de Autenticação no RabbitMQ:** O `CELERY_BROKER_URL` contém usuário ou senha inválidos.
2. **Conexão Bloqueada por Rede:** O serviço do worker foi erroneamente colocado fora da rede `scsi_v1_internal`.
3. **Falta de Acesso à Internet para IA:** O worker precisa da rede `scsi_v1_egress` para se comunicar com a API da OpenAI.
4. **Violação de Escopo:** O worker tentou rodar `manage.py migrate` no boot (estritamente proibido).

**Como Resolver:**
1. Valide se as redes configuradas no serviço incluem `scsi_v1_internal` e `scsi_v1_egress`:
   ```bash
   docker service inspect scsi_v1_celery_worker --format '{{json .Spec.TaskTemplate.Networks}}'
   ```
2. Teste a comunicação direta com o broker:
   ```bash
   docker exec -it $(docker ps -q -f "name=scsi_v1_celery_worker" | head -n 1) celery -A config inspect ping
   ```

---

### 2.3 Traefik Retorna 404 Not Found ou 502 Bad Gateway

**Sintomas:**
- Navegador exibe `404 page not found` com tipografia padrão do Traefik.
- Retorno HTTP 502 Bad Gateway ao tentar acessar `scsi.digital`.

**Causas Frequentes:**
1. **Rede `traefik_public` Ausente no App:** O serviço `app` não está conectado à mesma rede pública do Traefik.
2. **Porta do Load Balancer Incorreta:** A label `traefik.http.services.scsi.loadbalancer.server.port` está apontando para uma porta diferente de `8000`.
3. **Host Rule Não Coincidente:** O domínio solicitado na URL não coincide com a regra de `Host(...)` definida na label.

**Como Resolver:**
1. Inspecione as labels ativas do serviço `app`:
   ```bash
   docker service inspect scsi_v1_app --format '{{json .Spec.Labels}}'
   ```
2. Certifique-se de que a label de porta está configurada como:
   ```text
   traefik.http.services.scsi.loadbalancer.server.port=8000
   ```
3. Verifique se o Traefik detectou o backend:
   ```bash
   docker service logs scsi_v1_traefik | grep -i "server.port"
   ```

---

### 2.4 Certificado Wildcard TLS Não é Emitido (Erro ACME DNS-01)

**Sintomas:**
- O navegador exibe aviso de certificado inseguro (`TRAEFIK DEFAULT CERT`) ou conexões HTTPS são recusadas.
- O Traefik continua tentando obter o certificado sem sucesso.

**Causas Frequentes:**
1. **Token do Cloudflare Inválido ou Sem Permissão:** O token não possui permissão `Zone > DNS > Edit` na zona `scsi.digital`.
2. **Mistura de Desafios:** Configuração incorreta ativando simultaneamente `tlschallenge` e `dnschallenge` no mesmo resolver.
3. **Atraso de Propagação do Registro TXT:** Os servidores de validação do Let's Encrypt consultaram o DNS antes do registro propagar.

**Como Resolver:**
1. Verifique os logs do ACME no Traefik:
   ```bash
   docker service logs scsi_v1_traefik 2>&1 | grep -i "acme"
   ```
2. Valide o token Cloudflare diretamente via cURL:
   ```bash
   TOKEN=$(docker run --rm -v /run/secrets/CLOUDFLARE_DNS_API_TOKEN:/token:ro alpine cat /token)
   curl -s -X GET "https://api.cloudflare.com/client/v4/user/tokens/verify" \
        -H "Authorization: Bearer ${TOKEN}" \
        -H "Content-Type: application/json"
   ```
   *Esperado:* `{"result":{"status":"active"},"success":true,...}`.

---

### 2.5 HTTPS Funciona, mas Requisições POST Falham com CSRF 403 Forbidden

**Sintomas:**
- Telas de login ou submissão de formulários recusam com `403 Forbidden (CSRF verification failed)`.

**Causas Frequentes:**
1. **Origens Não Listadas em `CSRF_TRUSTED_ORIGINS`:** O cabeçalho `Origin` enviado pelo navegador não corresponde aos domínios cadastrados no Django.
2. **Encaminhamento de Protocolo Incorreto:** O proxy Traefik não está repassando o cabeçalho `X-Forwarded-Proto: https`, fazendo o Django acreditar que a requisição é insegura (HTTP simples).

**Como Resolver:**
1. Verifique se as seguintes variáveis estão declaradas no `.env` de produção:
   ```text
   ALLOWED_HOSTS=scsi.digital,.scsi.digital,localhost,127.0.0.1
   CSRF_TRUSTED_ORIGINS=https://scsi.digital,https://*.scsi.digital
   ```
2. Assegure que as seguintes diretivas estão presentes em `config/settings.py`:
   ```python
   SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
   USE_X_FORWARDED_HOST = True
   USE_X_FORWARDED_PORT = True
   ```

---

### 2.6 PostgreSQL Advisory Lock Preso em Deploy Interrompido

**Sintomas:**
- O comando de migração fica congelado indefinidamente no startup do container.
- Réplicas da aplicação web não sobem porque aguardam a liberação do lock.

**Como Resolver:**
1. Acesse o console do PostgreSQL:
   ```bash
   DB_CONTAINER=$(docker ps -q -f "name=scsi_v1_db" | head -n 1)
   docker exec -it "${DB_CONTAINER}" psql -U scsi_user -d scsi_db
   ```
2. Inspecione locks de assessoria ativos:
   ```sql
   SELECT pid, locktype, objid, mode, granted FROM pg_locks WHERE locktype = 'advisory';
   ```
3. Se houver lock órfão oriundo de uma sessão morta, libere todos os locks consultivos da sessão:
   ```sql
   SELECT pg_advisory_unlock_all();
   ```
4. Se necessário, finalize a conexão travada usando o `pid` identificado:
   ```sql
   SELECT pg_terminate_backend(pid);
   ```

---

### 2.7 Arquivos de Mídia Acessíveis Sem Autenticação

**Sintomas:**
- Um arquivo localizado em `/media/` pode ser baixado diretamente via navegador por um usuário não autenticado ou pertencente a outro tenant.

**Causa:**
- O Traefik ou um servidor web auxiliar foi configurado para servir a rota `/media/` estaticamente como diretório público.

**Como Resolver:**
1. Conforme a [ADR-007](adr/ADR-007-protected-media-storage.md) e [ADR-014](adr/ADR-014-named-docker-volume-media.md), a rota direta `/media/` **nunca** deve ser publicada no Traefik.
2. Todo download deve trafegar pela view protegida do Django:
   ```text
   /files/protected/<uuid:pk>/
   ```
   onde o `TenantProtectedMediaView` valida a sessão, a permissão do usuário e a correspondência do `tenant_id` antes de fazer o streaming do arquivo.
