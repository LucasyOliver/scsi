# Gestão de Segredos e Variáveis de Ambiente

Este documento estabelece as diretrizes e procedimentos para o gerenciamento seguro de credenciais, chaves criptográficas e variáveis de ambiente no **SCSI**, atendendo às seções 29 e 49 do [PRD](PRD.md).

---

## 1. Princípios Fundamentais de Segurança

1. **Zero Segredos no Controle de Versão:** É terminantemente proibido versionar arquivos com credenciais reais no repositório Git. O `.gitignore` bloqueia explicitamente qualquer variante de `.env` que não seja `.env.example`.
2. **Proibição Estrita de `source .env`:** Conforme a Seção 29.3 do PRD, nenhum script de deploy, backup ou manutenção pode invocar `source .env` ou `. .env`. Valores de ambiente devem ser passados via parâmetros formais de container ou lidos diretamente por bibliotecas seguras (`django-environ` / Docker Secrets).
3. **Privilégio Mínimo de Acesso:** Cada serviço recebe apenas os segredos estritamente necessários para o seu funcionamento. Por exemplo, o proxy Traefik não tem acesso à `OPENAI_API_KEY`, e o PostgreSQL não conhece o token DNS do Cloudflare.

---

## 2. Desenvolvimento vs. Produção

```mermaid
graph TD
    subgraph DevEnv["Ambiente Local (Desenvolvimento)"]
        LocalEnvFile[".env (raiz, gitignored)"]
        Compose[Docker Compose]
        LocalEnvFile -->|env_file| Compose
    end

    subgraph ProdEnv["Ambiente VPS (Produção)"]
        SwarmSecrets["Docker Secrets<br/>(Criptografado em Raft)"]
        ProdEnvFile[".env na VPS (Variáveis Não-Críticas)"]
        StackDeploy["docker stack deploy"]

        SwarmSecrets -->|Montado em /run/secrets/| StackDeploy
        ProdEnvFile -->|Injeção no serviço| StackDeploy
    end
```

| Aspecto | Ambiente Local | Ambiente de Produção |
|---|---|---|
| **Forma de Injeção** | Arquivo `.env` na raiz do projeto (`env_file` no Compose) | **Docker Secrets** nativos do Swarm + `.env` na VPS |
| **Persistência de Segredos** | Arquivo em disco no host local | Armazenamento criptografado no log Raft do Swarm Manager |
| **Ponto de Montagem** | Variáveis de ambiente de processo | Sistema de arquivos seguro em memória: `/run/secrets/<nome>` |

---

## 3. Catálogo de Segredos de Produção

| Nome do Secret | Descrição | Serviços com Acesso |
|---|---|---|
| `CLOUDFLARE_DNS_API_TOKEN` | Token da API do Cloudflare com escopo restrito (`Zone > DNS > Edit` em `scsi.digital`). | `traefik` |
| `DJANGO_SECRET_KEY` | Chave criptográfica mestra utilizada pelo Django para assinar cookies e sessões. | `app`, `celery_worker` |
| `POSTGRES_PASSWORD` | Senha do usuário do banco de dados relacional. | `db`, `app`, `celery_worker` |
| `RABBITMQ_DEFAULT_PASS` | Senha do usuário da mensageria RabbitMQ. | `rabbitmq`, `app`, `celery_worker`, `celery_beat` |
| `REDIS_PASSWORD` | Senha de autenticação do Redis (quando habilitada). | `redis`, `app`, `celery_worker`, `celery_beat` |
| `OPENAI_API_KEY` | Chave de acesso à API da OpenAI para operações de IA e resumos. | `celery_worker` (e `app` no streaming) |
| `EMAIL_HOST_PASSWORD` | Credencial de envio do servidor SMTP de notificações. | `celery_worker` |

---

## 4. Criação e Injeção de Docker Secrets

No servidor de produção (VPS), os segredos devem ser provisionados via CLI do Docker Swarm. 

> [!TIP]
> Utilize um espaço em branco antes do comando bash para evitar que a linha contendo o segredo seja gravada no histórico do shell (`HISTCONTROL=ignorespace` ou `ignoreboth`).

### 4.1 Criando o Secret do Cloudflare DNS
```bash
 printf '%s' 'seu_token_api_cloudflare_aqui' | docker secret create CLOUDFLARE_DNS_API_TOKEN -
```

### 4.2 Criando a Secret Key do Django
```bash
 python3 -c 'import secrets; print(secrets.token_urlsafe(50))' | docker secret create DJANGO_SECRET_KEY -
```

### 4.3 Criando Credenciais de Banco e IA
```bash
 printf '%s' 'senha_forte_postgres' | docker secret create POSTGRES_PASSWORD -
 printf '%s' 'senha_forte_rabbitmq' | docker secret create RABBITMQ_DEFAULT_PASS -
 printf '%s' 'sk-proj-chave-openai...' | docker secret create OPENAI_API_KEY -
```

### 4.4 Listando e Auditando Secrets
```bash
docker secret ls
```
A saída exibirá os nomes e IDs dos segredos, **sem** revelar o seu conteúdo:
```text
ID                          NAME                       CREATED             UPDATED
8v...                       CLOUDFLARE_DNS_API_TOKEN   2 hours ago         2 hours ago
9k...                       DJANGO_SECRET_KEY          2 hours ago         2 hours ago
```

---

## 5. Leitura dos Segredos na Aplicação

O Django lê as configurações através de `config/settings.py` utilizando utilitários que inspecionam primeiramente o diretório `/run/secrets/`:

```python
def get_secret(secret_name, default=None):
    secret_path = f"/run/secrets/{secret_name}"
    try:
        with open(secret_path, "r", encoding="utf-8") as f:
            return f.read().strip()
    except (FileNotFoundError, PermissionError):
        return os.getenv(secret_name, default)
```

No Traefik, o carregamento do token Cloudflare é configurado nativamente com a variável de caminho de arquivo:
```yaml
environment:
  - CF_DNS_API_TOKEN_FILE=/run/secrets/CLOUDFLARE_DNS_API_TOKEN
```
Isso garante que o valor do token nunca permaneça visível em comandos como `docker inspect` das tasks.
