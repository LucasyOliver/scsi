# ADR-006: Tools de IA Exclusivamente via Camada de Serviços (Sem ORM Direto)

## Status
Aceito

## Contexto
A integração com Large Language Models (OpenAI GPT-5.5-mini via LangChain e LangGraph) traz riscos de prompt injection e quebra de isolamento multi-tenant se o modelo puder gerar consultas SQL arbitrárias ou receber acesso irrestrito ao Django ORM.

## Decisão
O subsistema de IA é considerado **não confiável** sob a ótica de segurança.
- O LLM **NUNCA** receberá ferramentas de execução de queries SQL arbitrárias ou instâncias cruas de models/querysets do ORM.
- Toda interação da IA com o domínio dar-se-á por meio de **Tools de LangChain estritamente tipadas e delimitadas**, que invocam funções da camada de serviços (`services.py`).
- O `tenant_id` e o `user_id` são injetados diretamente pelo backend na inicialização do grafo de execução, sendo inacessíveis e imutáveis por comandos enviados no prompt pelo usuário.
- Nenhuma tool poderá executar mutações destrutivas sem confirmação humana explícita (Human-in-the-loop).

## Consequências
### Positivas
- Impossibilidade de vazamento de dados de outros tenants através de prompt injection direcionado a queries SQL.
- Auditoria centralizada de todas as leituras e operações acionadas pelo assistente de IA.

### Negativas
- Cada nova capacidade analítica da IA requer a criação de uma tool dedicada na camada de serviços.

## Rastreabilidade no PRD
- Seção 2 (Sumário Executivo)
- Seção 21, 22, 23 (Arquitetura e Segurança de IA)
- Seção 56 (ADR-006)
