# ADR-010: Advisory Lock no PostgreSQL para Migrations Concorrentes

## Status
Aceito

## Contexto
No Docker Swarm, durante o deploy com estratégia `start-first` ou em ambientes escalados horizontalmente, múltiplos containers da aplicação web iniciam simultaneamente. Se mais de uma instância tentar executar `python manage.py migrate` ao mesmo tempo, podem ocorrer condições de corrida, travamentos catastróficos de banco e corrupção da tabela `django_migrations`.

## Decisão
Implementar um comando de startup e pré-migração que utilize um **Advisory Lock no PostgreSQL** (função `pg_try_advisory_lock` / `pg_advisory_xact_lock` com uma chave hash estável do SCSI).
- Apenas o container que obtiver o lock executará as migrações de banco de dados.
- Os demais containers aguardarão a liberação do lock antes de subir o servidor WSGI (Gunicorn).
- Serviços de Celery worker e Celery beat são estritamente proibidos de rodar migrations no startup.

## Consequências
### Positivas
- Eliminação total de race conditions no banco durante deploys com múltiplas réplicas e rollbacks.
- Startup limpo e previsível em qualquer ambiente.

### Negativas
- Pequeno acréscimo de lógica no script de inicialização do container.

## Rastreabilidade no PRD
- Seção 31 (Estratégia de migrations e startup)
- Seção 56 (ADR-010)
