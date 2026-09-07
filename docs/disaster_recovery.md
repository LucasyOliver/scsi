# Plano de Recuperação de Desastres (Disaster Recovery)

Este documento estabelece o plano formal de recuperação de desastres (*Disaster Recovery Runbook*) para o **SCSI**, detalhando os procedimentos técnicos para restauração completa da operação após incidentes críticos de infraestrutura ou corrupção de dados, em conformidade com as seções 33.4 e 44 do [PRD](PRD.md).

---

## 1. Objetivos de Continuidade (RTO e RPO)

Para alinhar as expectativas de continuidade do negócio com a arquitetura enxuta de produção em VPS:

```mermaid
graph LR
    subgraph Metricas["Métricas de Recuperação"]
        RPO["RPO: <= 24 horas<br/>(Ponto de perda máxima aceitável)"]
        RTO["RTO: <= 2 horas<br/>(Tempo total de restauração operacional)"]
    end
```

- **RPO (Recovery Point Objective):** Até **24 horas**, garantido pela rotina diária de backup automatizado das 02:00 BRT.
- **RTO (Recovery Time Objective):** Até **2 horas**, compreendendo a recriação da VPS (se necessário), restauração do banco relacional, descompactação da mídia e testes de fumaça (*smoke tests*).

---

## 2. Cenários de Incidente Cobertos

1. **Cenário 1: Corrupção de Dados ou Deleção Acidental:** A infraestrutura da VPS está íntegra, mas houve inconsistência lógica ou exclusão indevida de dados no banco relacional ou no volume de anexos.
2. **Cenário 2: Perda Total da Instância VPS:** Falha irreparável de hardware, rescisão de provedor ou comprometimento do servidor que exija provisionamento de uma nova máquina Ubuntu virgem.

---

## 3. Ordem Sequencial de Restauração

Para evitar inconsistências entre estado de banco e arquivos de mídia, a recuperação deve obedecer estritamente à seguinte ordem cronológica:

```mermaid
sequenceDiagram
    autonumber
    actor Admin as Engenheiro de Operação
    participant App as Django Web / Workers
    participant PG as PostgreSQL
    participant FS as Volume de Mídia
    participant TF as Traefik Proxy

    Admin->>App: 1. Escala réplicas para 0 (suspende escritas concorrentes)
    Admin->>PG: 2. Restaura dump relacional consistente (pg_restore)
    Admin->>FS: 3. Descompacta árvore de arquivos e anexos por tenant
    Admin->>App: 4. Inicia réplica única de app em modo de teste
    Admin->>App: 5. Valida integridade e migrations pendentes
    Admin->>App: 6. Escala app e Celery workers para réplicas nominais
    Admin->>TF: 7. Restabelece tráfego público aos usuários
```

---

## 4. Runbook Operacional Passo a Passo

### Etapa 1: Suspender o Tráfego e Escritas Concorrentes
Evite que novos requests cheguem ao banco durante o processo de restore:
```bash
docker service scale scsi_v1_app=0 scsi_v1_celery_worker=0 scsi_v1_celery_beat=0
```

### Etapa 2: Localizar e Validar o Arquivo de Backup
Identifique o arquivo de dump mais recente no diretório de backups:
```bash
ls -lht /var/backups/scsi/scsi_db_*.dump | head -n 1
```
Valide a integridade do arquivo antes de restaurar:
```bash
pg_restore --list /var/backups/scsi/scsi_db_YYYYMMDD_HHMMSS.dump > /dev/null
echo $?
# Esperado: 0 (arquivo íntegro)
```

### Etapa 3: Restaurar o Banco de Dados PostgreSQL
Identifique o container do banco:
```bash
DB_CONTAINER=$(docker ps -q -f "name=scsi_v1_db" | head -n 1)
```

Execute a restauração limpando objetos existentes antes de recriá-los:
```bash
docker exec -i "${DB_CONTAINER}" pg_restore \
    -U scsi_user \
    -d scsi_db \
    --clean \
    --if-exists \
    --no-owner \
    --no-privileges < /var/backups/scsi/scsi_db_YYYYMMDD_HHMMSS.dump
```

### Etapa 4: Restaurar os Anexos e Arquivos de Mídia
Descompacte a árvore de arquivos de mídia correspondente à mesma data do dump de banco:
```bash
docker run --rm \
    -v scsi_v1_media_data:/media_dest \
    -v /var/backups/scsi:/backup_source:ro \
    alpine sh -c "rm -rf /media_dest/* && tar -xzf /backup_source/scsi_media_YYYYMMDD_HHMMSS.tar.gz -C /media_dest"
```

### Etapa 5: Validação com Réplica Única (Smoke Test)
Inicie uma única instância web para verificar conectividade e executar verificações sem risco:
```bash
docker service scale scsi_v1_app=1
```

Acompanhe o log da inicialização:
```bash
docker service logs scsi_v1_app --tail 100 -f
```

Verifique o healthcheck localmente:
```bash
curl -f http://localhost:8000/health/
```

### Etapa 6: Normalização dos Serviços de Produção
Após confirmar o funcionamento da aplicação, reestabeleça a escala padrão de todos os serviços:
```bash
docker service scale scsi_v1_app=2
docker service scale scsi_v1_celery_worker=2
docker service scale scsi_v1_celery_beat=1
```

---

## 5. Checklist de Verificação Pós-Recuperação

Concluída a restauração, execute o checklist operacional de conformidade:

- [ ] **Healthcheck:** Endpoint `/health/` responde HTTP 200 com JSON `{"status": "ok", "db": "ok"}`.
- [ ] **Autenticação:** Login no Django Admin (`/admin/`) e Dashboard autentica com sucesso.
- [ ] **Isolamento de Tenants:** Consultas em `/clients/` e `/policies/` retornam dados restritos ao tenant logado.
- [ ] **Anexos e Documentos:** Download de apólice ou vistoria em `/files/` conclui com sucesso através do endpoint seguro.
- [ ] **Filas Assíncronas:** Submissão de um relatório teste é processada pelo Celery sem erros no RabbitMQ.
- [ ] **Logs do Sistema:** Nenhuma exceção não tratada ou erro de banco em `docker service logs scsi_v1_app`.
