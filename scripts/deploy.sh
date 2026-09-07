#!/usr/bin/env bash
# ==============================================================================
# SCSI — Script de Deploy Automatizado em Docker Swarm
# Reflete Seção 46.17 a 46.30 e Seção 52 (Sprint 19) do PRD
# Proibição estrita de source .env (PRD Seção 29.3)
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
STACK_FILE="${ROOT_DIR}/stack.yml"
STACK_NAME="scsi_v1"

echo "=============================================================================="
echo " SCSI — Início da Rotina de Deploy (Docker Swarm)"
echo " Horário: $(date -Iseconds)"
echo " Stack: ${STACK_NAME} | Arquivo: ${STACK_FILE}"
echo "=============================================================================="

# 1. Validar se Docker Swarm está ativo
echo "==> [1/6] Verificando integridade do cluster Docker Swarm..."
SWARM_STATE=$(docker info --format '{{.Swarm.LocalNodeState}}' 2>/dev/null || echo "inactive")
if [ "$SWARM_STATE" != "active" ]; then
    echo "ERRO CRÍTICO: Docker Swarm não está ativo neste nó." >&2
    echo "Execute 'docker swarm init' antes de iniciar o deploy." >&2
    exit 1
fi
echo "  ✓ Docker Swarm ativo."

# 2. Assegurar que as redes overlay foram criadas
echo "==> [2/6] Verificando redes overlay..."
REQUIRED_NETWORKS=("traefik_public" "scsi_v1_internal" "scsi_v1_egress")
for net in "${REQUIRED_NETWORKS[@]}"; do
    if ! docker network inspect "$net" >/dev/null 2>&1; then
        echo "  ! Rede '${net}' não encontrada. Executando provisionamento automático..."
        bash "${SCRIPT_DIR}/create_networks.sh"
        break
    fi
done
echo "  ✓ Redes overlay verificadas com sucesso."

# 3. Validar existência dos segredos mandatórios
echo "==> [3/6] Verificando Docker Secrets obrigatórios..."
MANDATORY_SECRETS=("CLOUDFLARE_DNS_API_TOKEN" "DJANGO_SECRET_KEY" "POSTGRES_PASSWORD" "RABBITMQ_DEFAULT_PASS")
MISSING_SECRETS=()
for sec in "${MANDATORY_SECRETS[@]}"; do
    if ! docker secret inspect "$sec" >/dev/null 2>&1; then
        MISSING_SECRETS+=("$sec")
    fi
done

if [ ${#MISSING_SECRETS[@]} -gt 0 ]; then
    echo "ERRO CRÍTICO: Os seguintes Docker Secrets obrigatórios estão ausentes:" >&2
    for sec in "${MISSING_SECRETS[@]}"; do
        echo "  - ${sec}" >&2
    done
    echo "Execute 'bash scripts/create_secrets.sh' para provisioná-los antes do deploy." >&2
    exit 2
fi
echo "  ✓ Todos os segredos mandatórios estão presentes no Swarm."

# 4. Validar arquivo de stack
echo "==> [4/6] Validando manifesto stack.yml..."
if [ ! -f "$STACK_FILE" ]; then
    echo "ERRO CRÍTICO: Arquivo de stack '${STACK_FILE}' não encontrado." >&2
    exit 3
fi
echo "  ✓ Arquivo de stack localizado."

# 5. Executar deploy da stack
echo "==> [5/6] Disparando atualização da stack no Docker Swarm..."
docker stack deploy --with-registry-auth -c "$STACK_FILE" "$STACK_NAME"
echo "  ✓ Comando 'docker stack deploy' aceito pelo orquestrador."

# 6. Monitoramento de convergência dos serviços
echo "==> [6/6] Monitorando convergência dos serviços (timeout: 60s)..."
MAX_WAIT=60
ELAPSED=0
CONVERGED=false

while [ $ELAPSED -lt $MAX_WAIT ]; do
    SERVICES_OUTPUT=$(docker stack services "$STACK_NAME" 2>/dev/null || true)
    
    # Contabiliza serviços não convergidos (onde réplicas atuais != réplicas desejadas)
    # Ignora linha de cabeçalho
    UNCONVERGED=$(echo "$SERVICES_OUTPUT" | awk 'NR>1 {split($4, a, "/"); if (a[1] != a[2]) print $2}')
    
    if [ -z "$UNCONVERGED" ] && [ -n "$SERVICES_OUTPUT" ]; then
        CONVERGED=true
        break
    fi

    sleep 5
    ELAPSED=$((ELAPSED + 5))
    echo "  Aguardando convergência dos serviços (${ELAPSED}s/${MAX_WAIT}s)..."
done

echo ""
echo "Estado atual dos serviços da stack '${STACK_NAME}':"
docker stack services "$STACK_NAME"

if [ "$CONVERGED" = true ]; then
    echo ""
    echo "=============================================================================="
    echo " ✓ DEPLOY CONCLUÍDO COM SUCESSO!"
    echo " Horário: $(date -Iseconds)"
    echo " Todos os serviços atingiram o número desejado de réplicas."
    echo "=============================================================================="
    exit 0
else
    echo ""
    echo "AVISO: Alguns serviços ainda estão inicializando ou sofreram falhas na inicialização."
    echo "Consulte as tarefas com: 'docker stack ps ${STACK_NAME} --no-trunc'"
    echo "Consulte os logs com: 'docker service logs ${STACK_NAME}_app --tail 100'"
    exit 4
fi
