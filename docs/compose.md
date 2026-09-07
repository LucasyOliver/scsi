# Arquitetura Docker Compose (Desenvolvimento Local)

Este documento detalha o ambiente de desenvolvimento local do **SCSI** orquestrado via Docker Compose (`compose.yml`), refletindo com fidelidade a topologia de produção descrita nas seções 25 e 45 do [PRD](PRD.md).

---

## 1. Visão Geral da Topologia Local

O arquivo `compose.yml` espelha os componentes fundamentais de produção, permitindo que os desenvolvedores testem workflows assíncronos, mensageria e persistência com isolamento e reprodutibilidade.

```mermaid
graph TD
    subgraph Host["Máquina do Desenvolvedor"]
        Browser["Navegador / Dev<br/>(localhost:8000)"]
        RabbitMQAdmin["RabbitMQ UI<br/>(localhost:15672)"]
        PGClient["Postgres Client<br/>(localhost:5432)"]
    end

    subgraph Compose["Docker Compose"]
        subgraph Redes["Redes Bridge"]
            NetInternal["scsi_v1_internal"]
            NetEgress["scsi_v1_egress"]
            NetPublic["traefik_public"]
        end

        App["Serviço: app<br/>(Django / Gunicorn --reload)"]
        Worker["Serviço: celery_worker<br/>(Filas assíncronas)"]
        Beat["Serviço: celery_beat<br/>(Scheduler periódico)"]
        DB[("Serviço: db<br/>PostgreSQL 16 Alpine")]
        Redis[("Serviço: redis<br/>Redis 7 Alpine")]
        RabbitMQ[("Serviço: rabbitmq<br/>RabbitMQ 3 Management")]
    end

    Browser -->|Porta 8000| App
    RabbitMQAdmin -->|Porta 15672| RabbitMQ
    PGClient -->|Porta 5432| DB

    App --- NetInternal
    App --- NetPublic

    Worker --- NetInternal
    Worker --- NetEgress

    Beat --- NetInternal
    Beat --- NetEgress

    DB --- NetInternal
    Redis --- NetInternal
    RabbitMQ --- NetInternal
```

---

## 2. Catálogo de Serviços

| Serviço | Imagem / Build | Finalidade | Portas Mapeadas | Redes | Dependências |
|---|---|---|---|---|---|
| `app` | `Dockerfile` local | Aplicação Django/Gunicorn com hot-reload ativo (`--reload`). | `8000:8000` | `traefik_public`, `scsi_v1_internal` | `db`, `redis`, `rabbitmq` (healthy) |
| `db` | `postgres:16-alpine` | Banco de dados relacional principal com multi-tenancy. | `5432:5432` | `scsi_v1_internal` | Nenhuma |
| `redis` | `redis:7-alpine` | Cache em memória, backend de resultados do Celery e sessões. | `6379:6379` | `scsi_v1_internal` | Nenhuma |
| `rabbitmq` | `rabbitmq:3-management-alpine` | Message broker de alta confiabilidade para o Celery. | `5672:5672`, `15672:15672` (Management) | `scsi_v1_internal` | Nenhuma |
| `celery_worker` | `Dockerfile` local | Processador de tarefas assíncronas em background (relatórios, notificações, IA). | Nenhuma | `scsi_v1_internal`, `scsi_v1_egress` | `db`, `redis`, `rabbitmq` (healthy) |
| `celery_beat` | `Dockerfile` local | Agendador de tarefas periódicas recorrentes (crons do Celery). | Nenhuma | `scsi_v1_internal`, `scsi_v1_egress` | `redis`, `rabbitmq` (healthy) |

---

## 3. Volumes Persistentes

Para assegurar que o desenvolvimento não sofra perda acidental de dados ao reiniciar containers, 5 volumes nomeados são configurados:

| Volume | Ponto de Montagem | Conteúdo Armazenado |
|---|---|---|
| `postgres_data` | `/var/lib/postgresql/data` | Arquivos de dados do banco de dados PostgreSQL. |
| `redis_data` | `/data` | Dados persistidos e snapshots RDB/AOF do Redis. |
| `rabbitmq_data` | `/var/lib/rabbitmq` | Filas e estado de mensageria persistida do RabbitMQ. |
| `media_data` | `/app/media` | Uploads protegidos e anexos dos clientes/apólices ([ADR-014](adr/ADR-014-named-docker-volume-media.md)). |
| `static_data` | `/app/staticfiles` | Arquivos estáticos coletados via `collectstatic`. |

Além dos volumes nomeados, o código fonte local é montado via *bind mount* no container `app` e nos workers (`.:/app`), permitindo edições em tempo real sem necessidade de novo build de imagem.

---

## 4. Ordem de Inicialização e Healthchecks

Para evitar falhas de inicialização do Django decorrentes de bancos indisponíveis ou brokers não conectados, os serviços utilizam `depends_on` condicionados ao estado de saúde (`condition: service_healthy`):

1. **PostgreSQL (`db`):**
   ```yaml
   healthcheck:
     test: ["CMD-SHELL", "pg_isready -U scsi_user -d scsi_db"]
     interval: 5s
     timeout: 5s
     retries: 5
   ```
2. **Redis (`redis`):**
   ```yaml
   healthcheck:
     test: ["CMD", "redis-cli", "ping"]
     interval: 5s
     timeout: 3s
     retries: 5
   ```
3. **RabbitMQ (`rabbitmq`):**
   ```yaml
   healthcheck:
     test: ["CMD", "rabbitmq-diagnostics", "-q", "check_port_connectivity"]
     interval: 10s
     timeout: 10s
     retries: 5
   ```
4. **Aplicação Django (`app`):**
   ```yaml
   healthcheck:
     test: ["CMD-SHELL", "curl -f http://localhost:8000/health/ || exit 1"]
     interval: 10s
     timeout: 5s
     retries: 5
   ```

---

## 5. Guia Operacional do Compose

### Subir o ambiente completo
```bash
docker compose -f compose.yml up -d --build
```

### Acompanhar logs em tempo real
```bash
# Todos os serviços
docker compose -f compose.yml logs -f

# Apenas aplicação web e workers Celery
docker compose -f compose.yml logs -f app celery_worker
```

### Executar Migrations e Comandos de Gestão
```bash
# Executar migrações pendentes
docker compose -f compose.yml exec app python manage.py migrate

# Criar superusuário administrativo
docker compose -f compose.yml exec app python manage.py createsuperuser

# Popular base com dados de demonstração (seed)
docker compose -f compose.yml exec app python manage.py seed_demo

# Executar suíte de testes
docker compose -f compose.yml exec app python manage.py test
```

### Parar e Reiniciar Serviços
```bash
# Parar containers mantendo volumes de dados intactos
docker compose -f compose.yml down

# Parar e resetar completamente banco de dados e filas (CUIDADO: apaga dados de desenvolvimento)
docker compose -f compose.yml down -v
```

### Acesso aos Painéis Locais
- **Aplicação Web / Dashboard:** [http://localhost:8000](http://localhost:8000)
- **Django Admin:** [http://localhost:8000/admin/](http://localhost:8000/admin/)
- **Healthcheck:** [http://localhost:8000/health/](http://localhost:8000/health/)
- **RabbitMQ Management UI:** [http://localhost:15672](http://localhost:15672) (Usuário: `scsi_user` / Senha: `scsi_password`)
