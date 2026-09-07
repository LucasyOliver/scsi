# Políticas e Rotinas de Backup

Este documento estabelece a política de proteção de dados, rotinas de cópia de segurança e a especificação do script de backup automatizado do **SCSI**, conforme estipulado nas seções 33 e 44 do [PRD](PRD.md).

---

## 1. Escopo e Política de Backup

Para garantir a continuidade de negócios e a proteção de informações sensíveis e regulatórias dos corretores e segurados, a estratégia de backup abrange três pilares essenciais:

```mermaid
graph TD
    subgraph SCSIProducao["SCSI — Dados em Produção"]
        PG[("PostgreSQL 16<br/>(Tabelas, Relacionamentos, Auditoria)")]
        Media[("Volume media_data<br/>(Apólices, CNHs, Vistorias)")]
        ACME[("Certificados Traefik<br/>(acme.json)")]
    end

    subgraph ScriptBackup["scripts/backup.sh"]
        Dump["pg_dump -Fc<br/>(Consistência transacional)"]
        Tar["tar -czf<br/>(Árvore de arquivos de mídia)"]
        Rotacao["Política de Retenção<br/>(Rotação automática de 7 dias)"]
    end

    subgraph Destino["Armazenamento de Backup (/var/backups/scsi)"]
        BkpDB["scsi_db_YYYYMMDD_HHMMSS.dump"]
        BkpMedia["scsi_media_YYYYMMDD_HHMMSS.tar.gz"]
    end

    PG --> Dump --> BkpDB
    Media --> Tar --> BkpMedia
    Rotacao --> Destino
```

| Componente | Tipo de Backup | Frequência | Retenção Local | Retenção Externa |
|---|---|---|---|---|
| **PostgreSQL** | Dump lógico completo (`pg_dump -Fc`) com snapshot de transação consistente. | Diário (02:00 BRT) | 7 dias | 30 dias (Offsite / S3) |
| **Mídia e Anexos** | Arquivo compactado `.tar.gz` preservando permissões e caminhos por tenant. | Diário (03:00 BRT) | 7 dias | 30 dias (Offsite / S3) |
| **Certificados ACME** | Cópia segura de `/certificates/acme.json` com permissão estrita `600`. | Semanal / Pré-deploy | 14 dias | Não necessário (regenerável via DNS-01) |

---

## 2. Requisitos de Segurança do Backup

1. **Proteção de Credenciais:** É expressamente proibido imprimir ou ecoar senhas de banco ou tokens em logs do sistema ou stdout durante a execução do script.
2. **Permissões de Sistema de Arquivos:** O diretório de backup local `/var/backups/scsi` deve pertencer ao usuário `root` (ou usuário de serviço dedicado) com permissão estrita `700` (`drwx------`). Arquivos de dump gerados devem ter permissão `600`.
3. **Tratamento Rigoroso de Erros:** O script deve utilizar `set -euo pipefail`, abortando a rotina e retornando exit code diferente de zero se qualquer comando intermediário falhar.
4. **Validação de Integridade Imediata:** Após o dump do banco, o utilitário `pg_restore --list` deve ser executado para verificar se o arquivo não está corrompido ou truncado.

---

## 3. Especificação do Script `scripts/backup.sh`

Abaixo está o modelo padrão implementado para execução na VPS:

```bash
#!/usr/bin/env bash
# ==============================================================================
# SCSI — Script Automatizado de Backup de Produção
# ==============================================================================
set -euo pipefail

BACKUP_DIR="/var/backups/scsi"
TIMESTAMP="$(date +'%Y%m%d_%H%M%S')"
RETENTION_DAYS=7

mkdir -p "${BACKUP_DIR}"
chmod 700 "${BACKUP_DIR}"

echo "[$(date -Iseconds)] Iniciando rotina de backup do SCSI..."

# 1. Backup do Banco de Dados PostgreSQL
DB_CONTAINER=$(docker ps -q -f "name=scsi_v1_db" | head -n 1)
if [ -z "${DB_CONTAINER}" ]; then
    echo "ERRO: Container scsi_v1_db não encontrado." >&2
    exit 1
fi

DB_BACKUP_FILE="${BACKUP_DIR}/scsi_db_${TIMESTAMP}.dump"
echo "[$(date -Iseconds)] Gerando dump do PostgreSQL..."
docker exec "${DB_CONTAINER}" pg_dump -U scsi_user -d scsi_db -Fc > "${DB_BACKUP_FILE}"
chmod 600 "${DB_BACKUP_FILE}"

# Validação de integridade do dump
if ! pg_restore --list "${DB_BACKUP_FILE}" > /dev/null 2>&1; then
    echo "ERRO: O dump do banco de dados está corrompido ou truncado." >&2
    rm -f "${DB_BACKUP_FILE}"
    exit 2
fi
echo "[$(date -Iseconds)] Dump do PostgreSQL validado com sucesso: ${DB_BACKUP_FILE}"

# 2. Backup da Árvore de Mídia e Anexos dos Tenants
MEDIA_BACKUP_FILE="${BACKUP_DIR}/scsi_media_${TIMESTAMP}.tar.gz"
echo "[$(date -Iseconds)] Gerando compactação do volume de mídia..."

docker run --rm \
    -v scsi_v1_media_data:/media_source:ro \
    -v "${BACKUP_DIR}":/backup_dest \
    alpine tar -czf "/backup_dest/scsi_media_${TIMESTAMP}.tar.gz" -C /media_source .

chmod 600 "${MEDIA_BACKUP_FILE}"
echo "[$(date -Iseconds)] Backup de mídia concluído: ${MEDIA_BACKUP_FILE}"

# 3. Rotação de Backups Antigos (Limpeza baseada em tempo)
echo "[$(date -Iseconds)] Aplicando política de retenção (${RETENTION_DAYS} dias)..."
find "${BACKUP_DIR}" -type f -name "scsi_db_*.dump" -mtime +"${RETENTION_DAYS}" -delete
find "${BACKUP_DIR}" -type f -name "scsi_media_*.tar.gz" -mtime +"${RETENTION_DAYS}" -delete

echo "[$(date -Iseconds)] Rotina de backup finalizada com êxito."
exit 0
```

---

## 4. Agendamento via Cron no Host

Para automatizar a execução na VPS sem necessidade de intervenção humana, adicione a entrada na crontab do sistema (`sudo crontab -e`):

```cron
# Backup diário do SCSI às 02:00 da madrugada
0 2 * * * /opt/scsi/scripts/backup.sh >> /var/log/scsi_backup.log 2>&1
```

Acompanhe as execuções através do log do sistema:
```bash
tail -n 50 -f /var/log/scsi_backup.log
```
