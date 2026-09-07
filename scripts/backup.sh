#!/usr/bin/env bash
# ==============================================================================
# SCSI — Script Automatizado de Backup de Produção
# Reflete Seções 33, 44, 46.30 do PRD e docs/backup.md
# ==============================================================================
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-/var/backups/scsi}"
TIMESTAMP="$(date +'%Y%m%d_%H%M%S')"
RETENTION_DAYS=7

mkdir -p "${BACKUP_DIR}"
chmod 700 "${BACKUP_DIR}"

echo "=============================================================================="
echo " SCSI — Início da Rotina de Backup"
echo " Horário: $(date -Iseconds)"
echo " Destino: ${BACKUP_DIR}"
echo "=============================================================================="

# 1. Backup do Banco de Dados PostgreSQL
DB_CONTAINER=$(docker ps -q -f "name=scsi_v1_db" | head -n 1 || true)
if [ -z "${DB_CONTAINER}" ]; then
    echo "ERRO: Container scsi_v1_db não encontrado em execução." >&2
    exit 1
fi

DB_BACKUP_FILE="${BACKUP_DIR}/scsi_db_${TIMESTAMP}.dump"
echo "==> [1/3] Gerando dump consistente do PostgreSQL (${DB_BACKUP_FILE})..."
docker exec "${DB_CONTAINER}" pg_dump -U scsi_user -d scsi_db -Fc > "${DB_BACKUP_FILE}"
chmod 600 "${DB_BACKUP_FILE}"

# Validação de integridade do dump
if ! docker run --rm -v "${BACKUP_DIR}:/bkp:ro" postgres:16-alpine pg_restore --list "/bkp/scsi_db_${TIMESTAMP}.dump" > /dev/null 2>&1; then
    echo "ERRO CRÍTICO: O arquivo de dump do banco de dados está corrompido ou truncado." >&2
    rm -f "${DB_BACKUP_FILE}"
    exit 2
fi
echo "  ✓ Dump do banco validado com sucesso."

# 2. Backup do Volume de Mídia e Anexos
MEDIA_BACKUP_FILE="${BACKUP_DIR}/scsi_media_${TIMESTAMP}.tar.gz"
echo "==> [2/3] Gerando compactação da árvore de mídia dos tenants (${MEDIA_BACKUP_FILE})..."

docker run --rm \
    -v scsi_v1_media_data:/media_source:ro \
    -v "${BACKUP_DIR}":/backup_dest \
    alpine tar -czf "/backup_dest/scsi_media_${TIMESTAMP}.tar.gz" -C /media_source .

chmod 600 "${MEDIA_BACKUP_FILE}"
echo "  ✓ Volume de mídia compactado com sucesso."

# 3. Rotação de Backups Antigos (Limpeza baseada em tempo)
echo "==> [3/3] Aplicando política de retenção (${RETENTION_DAYS} dias)..."
find "${BACKUP_DIR}" -type f -name "scsi_db_*.dump" -mtime +"${RETENTION_DAYS}" -delete
find "${BACKUP_DIR}" -type f -name "scsi_media_*.tar.gz" -mtime +"${RETENTION_DAYS}" -delete
echo "  ✓ Rotação de arquivos concluída."

echo "=============================================================================="
echo " ✓ BACKUP FINALIZADO COM SUCESSO!"
echo " Horário: $(date -Iseconds)"
echo " Dump DB: ${DB_BACKUP_FILE}"
echo " Mídia:   ${MEDIA_BACKUP_FILE}"
echo "=============================================================================="
exit 0
