# ADR-013: Streaming de Chat de IA via HTTP Streaming

## Status
Aceito

## Contexto
O assistente de IA necessita fornecer respostas interativas em tempo real (token por token) para evitar tempos de espera elevados na UI. A introdução de WebSockets ou Django Channels aumentaria desnecessariamente a complexidade de infraestrutura (ASGI, Daphne/Uvicorn workers, camadas extras de autenticação por ticket/token).

## Decisão
Implementar o streaming de respostas de chat através de um endpoint HTTP tradicional utilizando `StreamingHttpResponse` do Django (Server-Sent Events / chunked transfer encoding):
- O endpoint opera sob uma sessão autenticada padrão do Django com cookies de sessão regulares.
- O backend orquestra a chamada com OpenAI via LangGraph/LangChain e despacha chunks incrementais de texto/Markdown.
- Ao término do stream, o histórico completo da mensagem é persistido de forma atômica no modelo `AIMessage`.
- O cliente consome o stream utilizando a Fetch API do navegador (`ReadableStream`).

## Consequências
### Positivas
- Elimina a necessidade de WebSockets, Channels ou servidores ASGI adicionais no MVP.
- Autenticação e tenant context herdados diretamente da infraestrutura HTTP padrão do Django.

### Negativas
- Conexão HTTP unidirecional para o stream, perfeitamente adequada ao caso de uso de resposta do chat.

## Rastreabilidade no PRD
- Seção 10 (RF-25)
- Seção 56 (ADR-013)
