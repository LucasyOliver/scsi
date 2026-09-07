# Topologia e Segurança de Redes

Este documento detalha a arquitetura de rede do **SCSI**, fundamentada nos princípios de menor privilégio (*Least Privilege*), isolamento estrito de tráfego e segmentação por papéis, conforme definido nas seções 26.2 e 27 do [PRD](PRD.md).

---

## 1. Topologia de Segmentação de Redes

A infraestrutura do SCSI divide o tráfego em três redes overlay dedicadas no Docker Swarm (e redes bridge equivalentes no Compose local):

```mermaid
graph LR
    subgraph InternetZone["Zona Pública (Internet)"]
        ClientHTTP["Navegadores Clientes"]
        ExternalAPIs["APIs Externas<br/>(OpenAI, SMTP, Webhooks)"]
    end

    subgraph OverlayNetworks["Redes Overlay do Swarm"]
        subgraph traefik_public["1. traefik_public (Pública / Ingress)"]
            Traefik["Traefik v3"]
            App["scsi_v1_app"]
        end

        subgraph scsi_v1_internal["2. scsi_v1_internal (Isolada / internal: true)"]
            App
            Worker["scsi_v1_celery_worker"]
            Beat["scsi_v1_celery_beat"]
            DB[("scsi_v1_db<br/>PostgreSQL")]
            Redis[("scsi_v1_redis<br/>Redis")]
            RabbitMQ[("scsi_v1_rabbitmq<br/>RabbitMQ")]
        end

        subgraph scsi_v1_egress["3. scsi_v1_egress (Saída Restrita / Egress)"]
            Worker
            Beat
        end
    end

    ClientHTTP -->|Portas 80 / 443| Traefik
    Traefik -->|Roteamento Seguro| App

    App <--> DB
    App <--> Redis
    App <--> RabbitMQ

    Worker <--> DB
    Worker <--> Redis
    Worker <--> RabbitMQ

    Worker -->|Chamadas de IA / E-mails| ExternalAPIs
```

---

## 2. Especificação das Redes

### 2.1 `traefik_public`
- **Tipo:** Overlay, `--scope swarm`, `--attachable`.
- **Visibilidade:** Exposta à Internet (ingress através do Traefik).
- **Membros:** Somente `traefik` e a aplicação web `app`.
- **Propósito:** Encaminhar requisições HTTPS públicas terminadas no Traefik para os processos WSGI do Django.
- **Isolamento:** Nenhum banco de dados ou worker de processamento tem autorização para ingressar nesta rede.

### 2.2 `scsi_v1_internal`
- **Tipo:** Overlay, `--scope swarm`, `--internal`.
- **Visibilidade:** Totalmente isolada do mundo exterior (*zero egress*, *zero ingress*).
- **Membros:** `app`, `celery_worker`, `celery_beat`, `db`, `redis`, `rabbitmq`.
- **Propósito:** Viabilizar a comunicação interna de alto desempenho entre backend, persistência de banco de dados, filas e cache.
- **Proteção contra Vazamento:** Por ter a flag `internal: true`, containers restritos a esta rede não conseguem abrir conexões com a Internet, impedindo exfiltração de dados mesmo na hipótese de execução de código malicioso no banco ou broker.

### 2.3 `scsi_v1_egress`
- **Tipo:** Overlay, `--scope swarm`.
- **Visibilidade:** Somente saída (*egress* para a Internet).
- **Membros:** `celery_worker`, `celery_beat`.
- **Propósito:** Permitir que tarefas em segundo plano consumam serviços de terceiros (como a API da OpenAI para geração de resumos e respostas, gateways de e-mail SMTP e serviços de mensageria).
- **Isolamento:** Desconectada do proxy reverso `traefik` e sem recepção de conexões externas diretas.

---

## 3. Matriz de Conectividade

A matriz abaixo estabelece estritamente quais comunicações são permitidas na infraestrutura:

| Serviço de Origem | Traefik | App Web | Celery Worker | Celery Beat | PostgreSQL | Redis | RabbitMQ | Internet (Entrada) | Internet (Saída) |
|---|---|---|---|---|---|---|---|---|---|
| **Internet Externa** | Sim (80/443) | Não | Não | Não | Não | Não | Não | — | — |
| **Traefik** | — | Sim (8000) | Não | Não | Não | Não | Não | Não | Não |
| **App Web** | Não | — | Não | Não | Sim (5432) | Sim (6379) | Sim (5672) | Não | Não |
| **Celery Worker** | Não | Não | — | Não | Sim (5432) | Sim (6379) | Sim (5672) | Não | Sim (APIs/IA) |
| **Celery Beat** | Não | Não | Não | — | Sim (5432) | Sim (6379) | Sim (5672) | Não | Sim (Webhooks) |
| **PostgreSQL** | Não | Não | Não | Não | — | Não | Não | Não | **Não** |
| **Redis** | Não | Não | Não | Não | Não | — | Não | Não | **Não** |
| **RabbitMQ** | Não | Não | Não | Não | Não | Não | — | Não | **Não** |

---

## 4. Criação e Validação das Redes no Swarm

Antes de efetuar o deploy da stack no servidor de produção, as redes devem ser criadas com os flags de segurança adequados:

```bash
# 1. Criação da rede pública gerenciada pelo Traefik
docker network create \
  --driver overlay \
  --attachable \
  --scope swarm \
  traefik_public

# 2. Criação da rede interna hermeticamente fechada
docker network create \
  --driver overlay \
  --scope swarm \
  --internal \
  scsi_v1_internal

# 3. Criação da rede de saída para integrações
docker network create \
  --driver overlay \
  --scope swarm \
  scsi_v1_egress
```

### Inspecionando a Integridade da Rede
```bash
# Confirmar flag "Internal": true na rede interna
docker network inspect scsi_v1_internal --format '{{.Internal}}'
# Saída esperada: true

# Verificar quais containers/tasks estão plugados em cada rede
docker network inspect scsi_v1_internal --format '{{json .Containers}}'
```
