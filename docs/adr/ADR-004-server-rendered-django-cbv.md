# ADR-004: Aplicação Web Server-Rendered com Django CBVs

## Status
Aceito

## Contexto
Projetos frequentemente incorrem em hipertrofia arquitetural ao adotar SPAs (React, Vue) e APIs REST completas (Django REST Framework) para aplicações administrativas de backoffice, introduzindo complexidades de autenticação por tokens, rotas duplicadas, serialização custosa e desalinhamento de estado.

## Decisão
Construir a interface do SCSI como uma aplicação **server-rendered** utilizando o Django Template Engine e **Class-Based Views (CBVs)** nativas.
- Endpoints JSON / AJAX específicos existirão apenas para funcionalidades dinâmicas estritamente necessárias (ex.: Kanban drag-and-drop, filtros dinâmicos de autocomplete, status de tarefas assíncronas).
- O chat de IA utilizará endpoint dedicado com HTTP streaming.
- A estilização consumirá as classes utilitárias do Tailwind CSS e padrões de design estabelecidos em `design_system/design-system.html`.

## Consequências
### Positivas
- Alta produtividade e manutenibilidade com uma base de código unificada.
- Proteção CSRF, tratamento de formulários e validação nativa out-of-the-box.
- Menor overhead de build de frontend e eliminação de dependências frágeis de npm no backend.

### Negativas
- Necessidade de Javascript cirúrgico para interações ricas (Kanban e chat).

## Rastreabilidade no PRD
- Seção 2 (Sumário Executivo)
- Seção 6 (Não objetivos)
- Seção 36 (UX/UI e Design System)
- Seção 56 (ADR-004)
