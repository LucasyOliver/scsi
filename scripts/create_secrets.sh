#!/usr/bin/env bash
# ==============================================================================
# SCSI — Gestão e Criação de Docker Secrets
# Reflete Seção 29, 46.10, 46.11 e 49 do PRD
# Proibição de source .env (PRD Seção 29.3)
# ==============================================================================
set -euo pipefail

echo "==> Verificando estado do Docker Swarm..."
SWARM_STATE=$(docker info --format '{{.Swarm.LocalNodeState}}' 2>/dev/null || echo "inactive")
if [ "$SWARM_STATE" != "active" ]; then
    echo "ERRO: O Docker Swarm não está ativo neste nó. Execute 'docker swarm init' primeiro." >&2
    exit 1
fi

create_secret_if_missing() {
    local secret_name="$1"
    local prompt_desc="$2"
    local default_generator="${3:-}"

    if docker secret inspect "$secret_name" >/dev/null 2>&1; then
        echo "  ✓ Secret '${secret_name}' já existe no Swarm."
        return 0
    fi

    echo "==> Provisionando secret '${secret_name}' (${prompt_desc})..."

    # Se uma variável de ambiente correspondente já estiver definida, utiliza-a
    local env_val="${!secret_name:-}"
    if [ -n "$env_val" ]; then
        printf '%s' "$env_val" | docker secret create "$secret_name" - >/dev/null
        echo "  ✓ Secret '${secret_name}' criado a partir da variável de ambiente."
        return 0
    fi

    # Se um gerador aleatório estiver disponível (ex: DJANGO_SECRET_KEY)
    if [ -n "$default_generator" ]; then
        local generated_val
        generated_val=$(eval "$default_generator")
        printf '%s' "$generated_val" | docker secret create "$secret_name" - >/dev/null
        echo "  ✓ Secret '${secret_name}' gerado aleatoriamente e criado com sucesso."
        return 0
    fi

    # Caso contrário, solicita leitura silenciosa interativa
    if [ -t 0 ]; then
        echo -n "Informe o valor para ${secret_name} (entrada oculta): "
        read -rs secret_input
        echo ""
        if [ -z "$secret_input" ]; then
            echo "AVISO: Nenhum valor informado. Pulando criação de '${secret_name}'."
            return 0
        fi
        printf '%s' "$secret_input" | docker secret create "$secret_name" - >/dev/null
        echo "  ✓ Secret '${secret_name}' criado interativamente com sucesso."
    else
        echo "AVISO: '${secret_name}' ausente e shell não-interativo. Crie manualmente via: 'printf \"%s\" \"VALOR\" | docker secret create ${secret_name} -'"
    fi
}

echo "==> Verificando Docker Secrets obrigatórios do SCSI..."

# 1. CLOUDFLARE_DNS_API_TOKEN
create_secret_if_missing "CLOUDFLARE_DNS_API_TOKEN" "Token API Cloudflare (Zone > DNS > Edit em scsi.digital)"

# 2. DJANGO_SECRET_KEY
create_secret_if_missing "DJANGO_SECRET_KEY" "Chave criptográfica Django" "python3 -c 'import secrets; print(secrets.token_urlsafe(50))'"

# 3. POSTGRES_PASSWORD
create_secret_if_missing "POSTGRES_PASSWORD" "Senha do banco PostgreSQL de produção"

# 4. RABBITMQ_DEFAULT_PASS
create_secret_if_missing "RABBITMQ_DEFAULT_PASS" "Senha da mensageria RabbitMQ de produção"

# 5. OPENAI_API_KEY
create_secret_if_missing "OPENAI_API_KEY" "Chave da API OpenAI"

# 6. EMAIL_HOST_PASSWORD
create_secret_if_missing "EMAIL_HOST_PASSWORD" "Senha do servidor SMTP de notificações"

echo "==> Verificação de Docker Secrets concluída."
docker secret ls
