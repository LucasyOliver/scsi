# Arquitetura Docker Swarm (Produção)

Este documento descreve a infraestrutura de produção do **SCSI**, orquestrada em modo Docker Swarm sobre Ubuntu VPS, conforme preconizado nas seções 26 e 46 do [PRD](PRD.md) e na [ADR-008](adr/ADR-008-docker-swarm-production.md).

---

## 1. Visão Geral da Arquitetura Swarm

O Docker Swarm foi escolhido como orquestrador por oferecer alta resiliência, isolamento de rede por overlay, gerenciamento nativo de segredos e atualizações sem tempo de inatividade (*zero-downtime rolling updates*), mantendo simplicidade operacional sem o *overhead* e a complexidade desnecessária do Kubernetes.

```mermaid
graph TD
    subgraph Internet["Internet / Clientes Cloudflare"]
        Users["Usuários HTTPS<br/>(scsi.digital / *.scsi.digital)"]
    end

    subgraph SwarmCluster["Docker Swarm Node (Ubuntu VPS)"]
        subgraph NetPublic["Overlay Network: traefik_public"]
            Traefik["Traefik v3<br/>(Edge Proxy / ACME DNS-01)"]
            AppSvc["scsi_v1_app<br/>(Django WSGI / Gunicorn)"]
        end

        subgraph NetInternal["Overlay Network: scsi_v1_internal (internal: true)"]
            AppSvc
            WorkerSvc["scsi_v1_celery_worker"]
            BeatSvc["scsi_v1_celery_beat"]
            DBSvc[("scsi_v1_db<br/>PostgreSQL 16")]
            RedisSvc[("scsi_v1_redis<br/>Redis 7")]
            RabbitSvc[("scsi_v1_rabbitmq<br/>RabbitMQ 3")]
        end

        subgraph NetEgress["Overlay Network: scsi_v1_egress"]
            WorkerSvc
            BeatSvc
        end

        Secrets["Docker Secrets<br/>(/run/secrets/*)"]
        Volumes["Named Volumes<br/>(postgres_data, media_data, etc.)"]
    end

    Users -->|Portas 80 / 443| Traefik
    Traefik -->|Roteamento Interno| AppSvc

    AppSvc --> DBSvc
    AppSvc --> RedisSvc
    AppSvc --> RabbitSvc

    WorkerSvc --> DBSvc
    WorkerSvc --> RedisSvc
    WorkerSvc --> RabbitSvc
    WorkerSvc -->|Saída para APIs de IA / Notificações| Internet

    Secrets -.-> Traefik
    Secrets -.-> AppSvc
    Secrets -.-> WorkerSvc

    DBSvc --- Volumes
    AppSvc --- Volumes
    WorkerSvc --- Volumes
```

---

## 2. Catálogo de Serviços da Stack (`scsi_v1`)

A stack de produção é definida no manifesto `stack.yml` e comporta os seguintes serviços:

| Serviço | Réplicas | Redes Conectadas | Modo de Deploy | Exposição Externa |
|---|---|---|---|---|
| `traefik` | 1 | `traefik_public` | Replicated | Portas 80 e 443 publicadas no host |
| `app` | 2+ | `traefik_public`, `scsi_v1_internal` | Replicated | Via Traefik (sem portas públicas do container) |
| `celery_worker` | 1+ | `scsi_v1_internal`, `scsi_v1_egress` | Replicated | **Nenhuma** (Proibido em `traefik_public`) |
| `celery_beat` | 1 | `scsi_v1_internal`, `scsi_v1_egress` | Replicated (singleton) | **Nenhuma** (Proibido em `traefik_public`) |
| `db` | 1 | `scsi_v1_internal` | Replicated (singleton) | **Nenhuma** (Acesso exclusivo interno) |
| `redis` | 1 | `scsi_v1_internal` | Replicated (singleton) | **Nenhuma** (Acesso exclusivo interno) |
| `rabbitmq` | 1 | `scsi_v1_internal` | Replicated (singleton) | **Nenhuma** (Acesso exclusivo interno) |

> [!WARNING]
> **Regra Crítica de Segurança:** Os serviços `celery_worker`, `celery_beat`, `db`, `redis` e `rabbitmq` **jamais** devem ser conectados à rede `traefik_public` nem ter suas portas mapeadas no host da VPS.

---

## 3. Resiliência e Estratégia de Deploy

### 3.1 Atualizações sem Downtime (`start-first`)
Para garantir que os usuários nunca recebam erros 502/504 durante lançamentos de novas versões da aplicação, o serviço `app` adota a diretiva `order: start-first`:

```yaml
deploy:
  replicas: 2
  update_config:
    parallelism: 1
    delay: 10s
    order: start-first
    failure_action: rollback
    monitor: 15s
    max_failure_ratio: 0.1
  rollback_config:
    parallelism: 1
    delay: 5s
    order: stop-first
  restart_policy:
    condition: on-failure
    delay: 5s
    max_attempts: 3
    window: 120s
```

1. O Docker Swarm inicia a **nova réplica** com a imagem atualizada;
2. A nova réplica passa pelo `healthcheck` HTTP (`/health/`);
3. Somente após a nova réplica estar no estado `healthy`, o Traefik passa a enviar tráfego para ela e o Swarm finaliza a réplica antiga;
4. Se o healthcheck falhar ou a nova réplica cair dentro da janela de monitoramento (`15s`), o Swarm dispara **rollback automático** imediato (`failure_action: rollback`).

### 3.2 Limites e Reservas de Recursos (QoS)
Para impedir que um processo de IA ou geração de relatório sature a memória ou CPU da VPS (*Out Of Memory Killer*), todos os serviços definem limites estritos:

```yaml
resources:
  limits:
    cpus: '1.50'
    memory: 1024M
  reservations:
    cpus: '0.25'
    memory: 256M
```

---

## 4. Migrations em Swarm Concorrente

Em ambientes orquestrados onde múltiplas réplicas da aplicação web são inicializadas simultaneamente, a execução de migrações de banco (`migrate`) precisa ser sincronizada para evitar corrupção da tabela `django_migrations`.

Conforme definido na [ADR-010](adr/ADR-010-postgresql-advisory-lock-migrations.md):
- O container `app` executa o script de entrypoint que adquire um **PostgreSQL Advisory Lock** (`pg_advisory_lock(742189)`).
- Apenas a réplica titular do lock executa o comando `manage.py migrate`.
- As réplicas concorrentes aguardam a liberação do lock antes de subir os workers do Gunicorn.
- Os serviços `celery_worker` e `celery_beat` são **estritamente proibidos** de rodar migrations.

---

## 5. Comandos de Operação do Swarm

### Deploy ou Atualização da Stack
```bash
docker stack deploy --with-registry-auth -c stack.yml scsi_v1
```

### Visualizar Estado dos Serviços
```bash
docker stack services scsi_v1
```

### Inspecionar Tasks e Distribuição das Réplicas
```bash
docker service ps scsi_v1_app
docker service ps scsi_v1_celery_worker
```

### Consultar Logs em Tempo Real
```bash
# Logs do serviço web
docker service logs scsi_v1_app --tail 200 -f

# Logs do Traefik
docker service logs scsi_v1_traefik --tail 100 -f
```

### Rollback Manual de Emergência
```bash
docker service update --rollback scsi_v1_app
```

### Escalonamento de Réplicas
```bash
docker service scale scsi_v1_app=4
docker service scale scsi_v1_celery_worker=2
```
