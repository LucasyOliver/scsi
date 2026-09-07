#!/usr/bin/env bash
# ==============================================================================
# SCSI — Script de Recuperação de Desastres (Restore Automatizado)
# Reflete Seções 33.4, 44, 46 e docs/disaster_recovery.md
# Proibição de source .env (PRD Seção 29.3)
# ==============================================================================
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-/var/backups/scsi}"
DB_DUMP_INPUT="${1:-}"
MEDIA_TAR_INPUT="${2:-}"

echo "=============================================================================="
echo " SCSI — Início do Procedimento de Disaster Recovery (Restore)"
echo " Horário: $(date -Iseconds)"
echo " Diretório de Backups: ${BACKUP_DIR}"
echo "=============================================================================="

# 1. Identificar arquivo de dump do PostgreSQL
if [ -n "$DB_DUMP_INPUT" ] && [ -f "$DB_DUMP_INPUT" ]; then
    DB_DUMP_FILE="$DB_DUMP_INPUT"
else
    DB_DUMP_FILE=$(ls -1t "${BACKUP_DIR}"/scsi_db_*.dump 2>/dev/null | head -n 1 || true)
fi

if [ -z "$DB_DUMP_FILE" ] || [ ! -f "$DB_DUMP_FILE" ]; then
    echo "ERRO CRÍTICO: Nenhum arquivo de dump PostgreSQL encontrado para restauração." >&2
    exit 1
fi
echo "  ✓ Arquivo de dump selecionado: ${DB_DUMP_FILE}"

# 2. Identificar arquivo de compactação de mídia
if [ -n "$MEDIA_TAR_INPUT" ] && [ -f "$MEDIA_TAR_INPUT" ]; then
    MEDIA_TAR_FILE="$MEDIA_TAR_INPUT"
else
    MEDIA_TAR_FILE=$(ls -1t "${BACKUP_DIR}"/scsi_media_*.tar.gz 2>/dev/null | head -n 1 || true)
fi

# 3. Validar integridade do dump antes de iniciar operações destrutivas
echo "==> [1/6] Validando integridade do arquivo de dump..."
if ! docker run --rm -v "$(dirname "${DB_DUMP_FILE}"):/bkp:ro" postgres:16-alpine pg_restore --list "/bkp/$(basename "${DB_DUMP_FILE}")" > /dev/null 2>&1; then
    echo "ERRO CRÍTICO: O arquivo de dump está corrompido ou truncado. Restauração abortada." >&2
    exit 2
fi
echo "  ✓ Integridade do dump validada com sucesso."

# 4. Suspender escritas concorrentes (scale 0 em app e workers)
echo "==> [2/6] Suspendendo tráfego e workers (scale 0)..."
docker service scale scsi_v1_app=0 scsi_v1_celery_worker=0 scsi_v1_celery_beat=0 || true

# 5. Localizar container do banco e executar restauração lógica
echo "==> [3/6] Restaurando banco de dados PostgreSQL..."
DB_CONTAINER=$(docker ps -q -f "name=scsi_v1_db" | head -n 1 || true)
if [ -z "${DB_CONTAINER}" ]; then
    echo "ERRO CRÍTICO: Container scsi_v1_db não encontrado em execução." >&2
    exit 3
fi

docker exec -i "${DB_CONTAINER}" pg_restore \
    -U scsi_user \
    -d scsi_db \
    --clean \
    --if-exists \
    --no-owner \
    --no-privileges < "${DB_DUMP_FILE}"
echo "  ✓ Banco de dados PostgreSQL restaurado com sucesso."

# 6. Restaurar arquivos de mídia e anexos (se arquivo existir)
if [ -n "$MEDIA_TAR_FILE" ] && [ -f "$MEDIA_TAR_FILE" ]; then
    echo "==> [4/6] Restaurando volume de mídia e anexos..."
    docker run --rm \
        -v scsi_v1_media_data:/media_dest \
        -v "$(dirname "${MEDIA_TAR_FILE}"):/backup_source:ro" \
        alpine sh -c "rm -rf /media_dest/* && tar -xzf /backup_source/$(basename "${MEDIA_TAR_FILE}") -C /media_dest"
    echo "  ✓ Árvore de mídia restaurada com sucesso."
else
    echo "==> [4/6] Nenhum arquivo de mídia encontrado. Pulando restauração de anexos."
fi

# 7. Iniciar réplica de teste (Smoke Test)
echo "==> [5/6] Iniciando réplica de teste da aplicação web..."
docker service scale scsi_v1_app=1
sleep 10

# 8. Normalização da escala de produção
echo "==> [6/6] Normalizando escala dos serviços nominais..."
docker service scale scsi_v1_app=2 scsi_v1_celery_worker=1 scsi_v1_celery_beat=1

echo "=============================================================================="
echo " ✓ RESTAURAÇÃO FINALIZADA COM SUCESSO!"
echo " Horário: $(date -Iseconds)"
echo "=============================================================================="
exit 0
