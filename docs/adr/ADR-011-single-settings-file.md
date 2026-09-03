# ADR-011: Arquivo Único de Configurações (`settings.py`)

## Status
Aceito

## Contexto
Padrões que fragmentam as configurações do Django em múltiplos arquivos (`settings/local.py`, `settings/production.py`, `settings/test.py`) tendem a gerar drift silencioso de comportamento, duplicação de listas (`INSTALLED_APPS`, `MIDDLEWARE`) e fragilidade na esteira de deploy.

## Decisão
Manter um **único arquivo de configuração** `config/settings.py` (ou `core/settings.py`), parametrizado de forma 100% dinâmica através de variáveis de ambiente gerenciadas por `django-environ` / `python-dotenv`:
- Variáveis como `DEBUG`, `SECRET_KEY`, `ALLOWED_HOSTS`, `DATABASE_URL`, `REDIS_URL`, `CELERY_BROKER_URL` e chaves de APIs externas determinam o comportamento do ambiente.
- Em desenvolvimento local, os valores padrão seguros são carregados a partir do `.env`.
- Em produção Swarm, os valores são injetados por variáveis do serviço e Docker Secrets.

## Consequências
### Positivas
- Total conformidade com a metodologia dos Twelve-Factor Apps (Config III).
- Eliminação de divergências de configuração entre ambientes de teste e produção.
- Menor área de superfície de bugs de configuração.

### Negativas
- Exige rigor na documentação de todas as variáveis no `.env.example`.

## Rastreabilidade no PRD
- Seção 9 (Restrições)
- Seção 29 (Secrets e variáveis de ambiente)
- Seção 56 (ADR-011)
