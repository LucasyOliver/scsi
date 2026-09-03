# ADR-005: Celery com RabbitMQ (Broker) e Redis (Backend/Cache)

## Status
Aceito

## Contexto
O SCSI demanda execução de tarefas demoradas em segundo plano (geração de resumos via IA, relatórios em PDF/CSV pesados, disparo de notificações, lembretes de renovação). O tempo de resposta web síncrono não deve ser degradado por esses processos.

## Decisão
Adotar o Celery para processamento assíncrono com divisão de responsabilidades estrita:
- **RabbitMQ:** Atua **exclusivamente como message broker** (fila de mensagens AMQP), garantindo entrega confiável, durabilidade de mensagens e controle de filas.
- **Redis:** Atua **exclusivamente como result backend do Celery e cache da aplicação Django**, provendo leitura rápida de status com TTLs automáticos.
- **Isolamento de Rede:** Os containers de Celery worker e Celery beat rodam estritamente na rede interna `scsi_v1_internal`, sem exposição ao Traefik ou à internet pública.

## Consequências
### Positivas
- Desacoplamento de tarefas pesadas do ciclo de requisição HTTP do usuário.
- Robustez e garantia de entrega com RabbitMQ.
- Alta velocidade para consultas de estado temporário no Redis.

### Negativas
- Dois serviços adicionais para monitoramento e configuração no Compose/Swarm.

## Rastreabilidade no PRD
- Seção 2 (Sumário Executivo)
- Seção 24 (Celery/RabbitMQ/Redis)
- Seção 56 (ADR-005)
