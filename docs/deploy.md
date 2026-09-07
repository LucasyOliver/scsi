# Manual de Deploy (Local e Produção)

Este documento apresenta o guia completo e sequencial de implantação do **SCSI**, cobrindo o ambiente de desenvolvimento local (Docker Compose) e o ambiente de produção em servidor Ubuntu VPS orquestrado com Docker Swarm, em estrita aderência às seções 45 e 46 do [PRD](PRD.md).

---

## Parte 1: Deploy em Desenvolvimento Local (Docker Compose)

### 1. Pré-requisitos
- **Python:** 3.13 ou superior instalado;
- **Docker:** Docker Desktop ou Docker Engine funcional;
- **Git:** Instalado e configurado.

### 2. Preparação do Ambiente Virtual
```bash
# Criar o ambiente virtual isolado
python3 -m venv .venv

# Ativar no Linux / macOS
source .venv/bin/activate

# Ativar no Windows (PowerShell)
# .\.venv\Scripts\Activate.ps1
```

### 3. Instalação das Dependências
```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 4. Configuração das Variáveis Locais
Copie o modelo de variáveis de desenvolvimento:
```bash
cp .env.example .env
```
Verifique as variáveis de conexão com banco, redis e rabbitmq apontando para os serviços do container local.

### 5. Inicialização da Stack Local
Inicie todos os containers em segundo plano compilando a imagem do app:
```bash
docker compose -f compose.yml up -d --build
```

### 6. Execução de Migrations
Após os serviços reportarem estado saudável (`healthy`):
```bash
docker compose -f compose.yml exec app python manage.py migrate
```

### 7. Criação do Superusuário Administrativo
```bash
docker compose -f compose.yml exec app python manage.py createsuperuser
```

### 8. Carga de Dados de Demonstração (Seed)
```bash
docker compose -f compose.yml exec app python manage.py seed_demo
```

### 9. Servidor de Documentação MkDocs
```bash
mkdocs serve
```
A documentação interativa ficará acessível em [http://localhost:8000](http://localhost:8000) (ou [http://localhost:8001](http://localhost:8001) se a porta padrão estiver ocupada pela aplicação).

---

## Parte 2: Deploy em Produção (Ubuntu VPS + Docker Swarm)

> [!IMPORTANT]
> Todos os comandos a seguir devem ser executados na VPS de produção por usuário com privilégios `sudo`. Comandos destrutivos ou de deleção não devem ser automatizados sem aprovação manual explícita.

### Roteiro Sequencial das 30 Etapas de Produção

#### Etapa 1 — Validação de Pré-requisitos
Certifique-se de que a VPS executa Ubuntu LTS suportado, que o domínio `scsi.digital` está delegado na zona DNS do Cloudflare e que você possui credenciais de acesso ao GHCR (GitHub Container Registry).

#### Etapa 2 — Atualização de Pacotes do Sistema
```bash
sudo apt update && sudo apt upgrade -y
```

#### Etapa 3 — Instalação do Docker Engine Oficial
Instale o Docker utilizando o repositório oficial da Docker Inc.:
```bash
sudo apt install -y ca-certificates curl gnupg lsb-release
sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
sudo chmod a+r /etc/apt/keyrings/docker.gpg

echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu $(lsb_release -cs) stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null

sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
```

#### Etapa 4 — Validação do Docker
```bash
docker run --rm hello-world
```

#### Etapa 5 — Inicialização do Cluster Swarm
```bash
docker swarm init
```
O nó será promovido a Manager do cluster Swarm.

#### Etapa 6 — Criação da Rede Pública (Ingress)
```bash
docker network create --driver overlay --attachable --scope swarm traefik_public
```

#### Etapa 7 — Criação da Rede Interna (Isolada)
```bash
docker network create --driver overlay --scope swarm --internal scsi_v1_internal
```

#### Etapa 8 — Criação da Rede de Egress (Saída)
```bash
docker network create --driver overlay --scope swarm scsi_v1_egress
```

#### Etapa 9 — Obtenção do Token de API Cloudflare
No painel do Cloudflare:
- Navegue em: **My Profile > API Tokens > Create Token**
- Selecione o template: **Edit zone DNS**
- Em Zone Resources: **Include > Specific zone > scsi.digital**
- Crie o token e copie o valor gerado.

#### Etapa 10 — Criação do Secret do Cloudflare no Swarm
```bash
 printf '%s' 'TOKEN_COPIADO' | docker secret create CLOUDFLARE_DNS_API_TOKEN -
```

#### Etapa 11 — Criação dos Demais Secrets Críticos
```bash
 python3 -c 'import secrets; print(secrets.token_urlsafe(50))' | docker secret create DJANGO_SECRET_KEY -
 printf '%s' 'SENHA_POSTGRES_PROD' | docker secret create POSTGRES_PASSWORD -
 printf '%s' 'SENHA_RABBITMQ_PROD' | docker secret create RABBITMQ_DEFAULT_PASS -
 printf '%s' 'sk-proj-CHAVE_OPENAI' | docker secret create OPENAI_API_KEY -
```

#### Etapa 12 — Clonagem do Repositório do Projeto
```bash
git clone https://github.com/pycodebr/scsi.git /opt/scsi
cd /opt/scsi
```

#### Etapa 13 — Configuração do `.env` de Produção
Crie o arquivo `/opt/scsi/.env` com valores reais e restritos (permissão `600`):
```text
DEBUG=False
ALLOWED_HOSTS=scsi.digital,.scsi.digital,localhost,127.0.0.1
CSRF_TRUSTED_ORIGINS=https://scsi.digital,https://*.scsi.digital
DATABASE_URL=postgres://scsi_user:SENHA_POSTGRES_PROD@db:5432/scsi_db
REDIS_URL=redis://redis:6379/0
CELERY_BROKER_URL=amqp://scsi_user:SENHA_RABBITMQ_PROD@rabbitmq:5672//
SECURE_SSL_REDIRECT=True
SESSION_COOKIE_SECURE=True
CSRF_COOKIE_SECURE=True
```
> [!CAUTION]
> Nunca commite ou compartilhe o arquivo `.env` de produção.

#### Etapa 14 — Autenticação no GHCR
```bash
docker login ghcr.io
```

#### Etapa 15 — Build da Imagem de Produção
```bash
docker build -t ghcr.io/pycodebr/scsi_v1:latest .
```

#### Etapa 16 — Envio da Imagem para o Registro
```bash
docker push ghcr.io/pycodebr/scsi_v1:latest
```

#### Etapa 17 — Deploy da Stack no Swarm
```bash
docker stack deploy --with-registry-auth -c stack.yml scsi_v1
```

#### Etapa 18 — Verificação dos Serviços
```bash
docker stack services scsi_v1
```
Aguarde até que todas as réplicas reportem o estado desejado (ex: `app 2/2`, `traefik 1/1`).

#### Etapa 19 — Inspeção das Tasks
```bash
docker service ps scsi_v1_app
```

#### Etapa 20 — Verificação de Logs
```bash
docker service logs scsi_v1_app --tail 200
```

#### Etapa 21 — Validação do Endpoint de Healthcheck
```bash
curl -I https://scsi.digital/health/
```
*Saída esperada:* `HTTP/2 200`.

#### Etapa 22 — Auditoria do Traefik
Verifique os logs do Traefik para garantir a detecção correta dos serviços e ausência de erros de proxy:
```bash
docker service logs scsi_v1_traefik --tail 100
```

#### Etapa 23 — Emissão do Certificado Wildcard
Confirme a geração do certificado com Subject Alternative Name `*.scsi.digital` no log do Traefik.

#### Etapa 24 — Confirmação do Desafio DNS-01
Verifique se a resolução de desafio ACME via API Cloudflare foi concluída com sucesso.

#### Etapa 25 — Homologação HTTPS e CSRF
Acesse o painel web em `https://scsi.digital/admin/` via navegador. Efetue login e certifique-se de que o token CSRF é aceito sem rejeições 403.

#### Etapa 26 — Teste de Persistência de Dados
Reinicie o serviço de banco de dados e confirme que as tabelas e dados permanecem intactos:
```bash
docker service update --force scsi_v1_db
```

#### Etapa 27 — Teste de Reinício Controlado
Reinicie uma réplica da aplicação web e confirme que o tráfego de usuários é absorvido pelas demais réplicas sem indisponibilidade.

#### Etapa 28 — Teste de Atualização sem Downtime (`start-first`)
Atualize o serviço `app` e acompanhe a inicialização da nova réplica antes da destruição da antiga:
```bash
docker service update --image ghcr.io/pycodebr/scsi_v1:latest scsi_v1_app
docker service ps scsi_v1_app
```

#### Etapa 29 — Validação de Rollback Automático
Simule uma imagem inválida ou que falhe no healthcheck e verifique o retorno automático da stack para o estado funcional anterior sem intervenção manual.

#### Etapa 30 — Execução dos Scripts Operacionais
```bash
./scripts/deploy.sh
./scripts/backup.sh
```
Ambos devem executar com saída clara e retornar exit code `0`.
