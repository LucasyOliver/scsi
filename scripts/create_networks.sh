#!/usr/bin/env bash
# ==============================================================================
# SCSI — Criação Idempotente de Redes Overlay do Docker Swarm
# Reflete Seção 26.2, 46.6, 46.7, 46.8 do PRD
# ==============================================================================
set -euo pipefail

echo "==> Verificando estado do Docker Swarm..."
SWARM_STATE=$(docker info --format '{{.Swarm.LocalNodeState}}' 2>/dev/null || echo "inactive")
if [ "$SWARM_STATE" != "active" ]; then
    echo "ERRO: O Docker Swarm não está ativo neste nó. Execute 'docker swarm init' antes de criar as redes." >&2
    exit 1
fi

echo "==> Provisionando redes overlay..."

# 1. traefik_public: pública / ingress (compartilhada com Traefik e app)
if ! docker network inspect traefik_public >/dev/null 2>&1; then
    echo "Criando rede overlay 'traefik_public' (attachable, scope swarm)..."
    docker network create \
        --driver overlay \
        --attachable \
        --scope swarm \
        traefik_public
    echo "  ✓ Rede 'traefik_public' criada com sucesso."
else
    echo "  ✓ Rede 'traefik_public' já existe."
fi

# 2. scsi_v1_internal: hermeticamente isolada (internal: true, zero egress/ingress)
if ! docker network inspect scsi_v1_internal >/dev/null 2>&1; then
    echo "Criando rede overlay 'scsi_v1_internal' (internal: true, scope swarm)..."
    docker network create \
        --driver overlay \
        --scope swarm \
        --internal \
        scsi_v1_internal
    echo "  ✓ Rede 'scsi_v1_internal' criada com sucesso."
else
    echo "  ✓ Rede 'scsi_v1_internal' já existe."
fi

# 3. scsi_v1_egress: saída para internet externa (APIs de IA, SMTP, webhooks)
if ! docker network inspect scsi_v1_egress >/dev/null 2>&1; then
    echo "Criando rede overlay 'scsi_v1_egress' (scope swarm)..."
    docker network create \
        --driver overlay \
        --scope swarm \
        scsi_v1_egress
    echo "  ✓ Rede 'scsi_v1_egress' criada com sucesso."
else
    echo "  ✓ Rede 'scsi_v1_egress' já existe."
fi

echo "==> Todas as redes overlay do SCSI foram configuradas com sucesso."
exit 0
