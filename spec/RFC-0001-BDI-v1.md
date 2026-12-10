# RFC-0001: MCP Bidirectional Initiative Protocol (`mcp-bdi/1.0`)

- **Status:** Draft v1.0
- **Protocol Identifier:** `mcp-bdi/1.0`
- **Experimental Capability Key:** `capabilities.experimental["mcp.bdi"]`
- **Discovery Endpoint:** `/.well-known/mcp-bdi.json`
- **Reference Implementation:** `fastmcp-bdi` (Python / FastMCP 4.2+)

---

## 1. Motivação e Definição do Problema

O **Model Context Protocol (MCP)** é bidirecional na troca de mensagens JSON-RPC 2.0 *enquanto uma sessão está aberta*, mas é **estritamente assimétrico na iniciativa de sessão**:

1. Apenas o **Chamador (Cliente/Host)** pode abrir uma sessão (`initialize`).
2. O **Chamado (Servidor)** é passivo: se a tarefa levar minutos ou horas, ou se um evento externo ocorrer após o encerramento da conexão HTTP original, o servidor MCP não possui mecanismo nativo, padronizado e autenticado para **assumir a iniciativa**, abrir uma nova sessão MCP contra o parceiro (ou um Roteador) e entregar o retorno cumprindo um contrato estrito.

O protocolo **MCP-BDI (Bidirectional Initiative)** resolve a **simetria de iniciativa** mantendo **100% de compatibilidade** com o MCP oficial:

- **Agnóstico à presença de IA:** Funciona de maneira idêntica entre Agentes de IA (Voz, Engenharia/CAD, Navegação Web), entre um sistema determinístico (Chat Omnichannel, ERP, Worker) e um Agente, ou entre dois sistemas 100% determinísticos.
- **Entrega de Contrato no Consumo:** No ato do consumo, o nó emissor já entrega uma **Concessão de Iniciativa Reversa (`InitiativeGrant`)** contendo endereço de retorno, token OAuth/JWT com escopo estrito, TTL (expiração), limite de transitividade (`max_depth`) e opcionalmente o `expected_output_schema` do payload de retorno.
- **Degradação Elegante (Graceful Degradation):** Clientes MCP tradicionais que desconhecem o BDI continuam operando normalmente sem qualquer quebra.

---

## 2. As 4 Primitivas Universais do Núcleo Agnóstico

### 2.1. Identidade e Descoberta Neutra (`PeerCard`)

Todo nó compatível (seja um worker determinístico, um agente de IA ou um Roteador BDI) expõe um manifesto público em `GET /.well-known/mcp-bdi.json` (e opcionalmente suas chaves públicas em `GET /.well-known/jwks.json`):

```json
{
  "protocol": "mcp-bdi/1.0",
  "peer_id": "omnichannel-core",
  "name": "Omnichannel Chat Gateway",
  "mcp_endpoint": "https://omni.internal/mcp",
  "supports_reverse_init": true,
  "supports_handshake_grant": true,
  "auth_algorithms": ["EdDSA", "RS256", "HS256"],
  "jwks_uri": "https://omni.internal/.well-known/jwks.json",
  "callback_tools": ["on_job_completed", "request_customer_confirmation"]
}
```

### 2.2. Envelope de Concessão de Iniciativa Reversa (`InitiativeGrant`)

Estrutura autossuficiente entregue pelo Nó A ao Nó B (durante o handshake `initialize` em `capabilities.experimental["mcp.bdi"]`, via tool `bdi__register_grant`, ou embutida no payload de delegação):

| Campo | Tipo | Obrigatório | Descrição |
|---|---|---|---|
| `grant_id` | `string` | Sim | Identificador único da concessão (`jti` do JWT). |
| `correlation_id` | `string` | Sim | Identificador transversal da árvore de chamadas assíncronas. |
| `issuer_peer_id` | `string` | Sim | Identificador do nó emissor (ou Roteador) que autoriza o retorno (`iss`). |
| `subject_peer_id` | `string \| null` | Não | Identificador do nó receptor autorizado (`sub`). |
| `callback_uri` | `string (URI)` | Sim | Endpoint Streamable HTTP MCP para abertura da sessão reversa. |
| `access_token` | `string (JWT)` | Sim | Token OAuth/JWT assinado contendo `iss`, `sub`, `aud`, `jti`, `exp`, `scope`, `bdi_corr`, `bdi_max_depth`. |
| `allowed_scopes` | `string[]` | Sim | Lista estrita de nomes de tools MCP que o receptor pode descobrir e invocar no retorno. |
| `issued_at` | `string (ISO-8601)` | Sim | Timestamp UTC de emissão. |
| `expires_at` | `string (ISO-8601)` | Sim | Timestamp UTC limite do TTL. Após esse instante a concessão é inválida. |
| `max_depth` | `integer >= 0` | Sim | Controle anti-transitividade (`0` = retorno direto apenas; `>0` = permite sub-delegação controlada). |
| `current_depth` | `integer >= 0` | Sim | Profundidade atual na cadeia de delegação (`0` na origem). |
| `single_use` | `boolean` | Não | Se `true`, o grant é consumido e revogado automaticamente após a primeira chamada reversa bem-sucedida. |
| `expected_output_schema` | `object \| null` | Não | JSON Schema Draft 2020-12 exigido para os argumentos da chamada reversa. |

### 2.3. Ciclo de Vida da Concessão e Inversão de Iniciativa

Todo nó `mcp-bdi/1.0` expõe três tools de protocolo reservadas sob o namespace `bdi__*`:

- `bdi__register_grant(grant)`: Registra e valida uma concessão `InitiativeGrant` no store local/distribuído do nó chamado, liberando imediatamente a conexão síncrona.
- `bdi__revoke_grant(grant_id, reason?)`: Permite ao emissor revogar antecipadamente uma concessão antes do vencimento do TTL.
- `bdi__grant_status(grant_id)`: Consulta estado (`active`, `expired`, `revoked`, `consumed`) e TTL restante.

**Quando o Nó B assume a iniciativa (Inversão de Papéis):**

1. Valida localmente se o `InitiativeGrant` está ativo, dentro do TTL, se a `target_tool` pertence a `allowed_scopes` e se o payload satisfaz `expected_output_schema` (quando presente).
2. Abre uma nova sessão cliente MCP via Streamable HTTP contra `callback_uri` enviando os headers HTTP:
   - `Authorization: Bearer <access_token>`
   - `X-BDI-Grant-ID: <grant_id>`
   - `X-BDI-Correlation-ID: <correlation_id>`
   - `X-BDI-Caller-Peer-ID: <peer_id>`
3. Executa `tools/call` na ferramenta autorizada do Nó A (ou do Roteador).

### 2.4. Roteador Agnóstico (`BDIRouter` / Session Broker)

Em topologias multi-nó (Hub-and-Spoke), os nós não precisam conhecer os endereços uns dos outros nem expor portas através de NAT/firewalls para todos os pares:

1. **Registro de Nós:** Nós anunciam seu `peer_id`, `mcp_endpoint` e capacidades ao Roteador.
2. **Delegação Mediada (`bdi__delegate`):** O Nó A solicita ao Roteador a execução assíncrona ou síncrona em `target_peer_id`, entregando seu `caller_grant`.
3. **Isolamento Zero-Trust e Sealed JWE Proxy Grant (Stateless por padrão na v0.2+):** O Roteador valida a matriz de políticas e emite um **Proxy Grant** apontando `callback_uri` para o **próprio Roteador**. Na implementação de referência `v0.2.0+`, a rota original (`caller_grant`) é selada criptograficamente dentro do próprio JWT do Proxy Grant via **RFC 7516 JWE (`alg=dir`, `enc=A256GCM`, claim `bdi_jwe`)** usando a chave secreta do Roteador (`RouteSealer`). Assim, o Worker continua incapaz de ler o endpoint privado do chamador, enquanto o Roteador opera de forma **100% stateless** (sobrevivendo a reinícios ou escalonamento serverless multi-réplica **sem exigir Redis nem banco de dados**). Opcionalmente, stores plugáveis (`KeyValueGrantStore` / `FileTreeStore` 100% Python, `SQLiteGrantStore` ou `RedisGrantStore`) garantem revogação antecipada e `single_use` distribuído.
4. **Retorno Mediado (`bdi__router_callback`) e Barramento Declarativo de Eventos (`bdi__subscribe` / `bdi__publish_event`):** Horas depois, o Nó B aciona o Roteador usando o Proxy Grant; o Roteador valida o token (desempacotando o JWE em memória se a rota não estiver em cache local) e entrega o resultado diretamente na tool de retorno autorizada do Nó A. Além de delegação 1:1, o Roteador também suporta assinaturas declarativas de eventos com *fan-out* (`bdi__subscribe`, `bdi__unsubscribe`, `bdi__list_subscriptions`, `bdi__publish_event`).

---

## 3. Regras de Segurança Zero-Trust (Prevenção de *Confused Deputy*)

1. **Princípio do Menor Privilégio Dinâmico (`tools/list`):** Quando uma sessão é autenticada com um token de `InitiativeGrant`, o servidor **DEVE** filtrar a resposta de `tools/list` para exibir exclusivamente as ferramentas contidas em `allowed_scopes`. Ferramentas internas permanecem invisíveis.
2. **Bloqueio Estrito na Execução (`tools/call`):** Qualquer tentativa de invocar uma ferramenta fora de `allowed_scopes` (incluindo tools administrativas `bdi__*` não autorizadas), com token expirado, assinatura inválida, `aud` divergente ou `grant_id` revogado/consumido **DEVE** ser rejeitada antes da execução da função.
3. **Anti-Transitividade (`max_depth`):** Um nó que recebeu um grant com `max_depth: 0` está proibido de sub-delegar esse grant a um terceiro nó C. Quando `max_depth > 0`, toda sub-delegação incrementa `current_depth` em `+1`, exige `current_depth <= max_depth`, restringe `allowed_scopes` a um subconjunto do grant pai e limita `expires_at <= parent.expires_at`.

---

## 4. Códigos de Erro Padronizados

| Código | Constante | Significado |
|---|---|---|
| `-32001` | `BDI_INVALID_TOKEN` | Assinatura JWT inválida, malformada ou `aud` incompatível. |
| `-32002` | `BDI_GRANT_EXPIRED` | O TTL da concessão (`exp` / `expires_at`) expirou. |
| `-32003` | `BDI_SCOPE_FORBIDDEN` | A tool invocada não pertence aos `allowed_scopes` do Grant. |
| `-32004` | `BDI_GRANT_REVOKED` | A concessão foi revogada antecipadamente ou já consumida (`single_use`). |
| `-32005` | `BDI_GRANT_NOT_FOUND` | Nenhum Grant registrado para o `grant_id` informado. |
| `-32006` | `BDI_DEPTH_EXCEEDED` | Tentativa de sub-delegação além de `max_depth`. |
| `-32007` | `BDI_CONTRACT_VIOLATION` | Payload de retorno violou o `expected_output_schema` do Grant. |
| `-32008` | `BDI_ROUTE_FORBIDDEN` | Política do Roteador negou a comunicação entre os pares. |
| `-32009` | `BDI_PEER_NOT_FOUND` | O `peer_id` de destino não está registrado no Roteador. |

---

## 4.1. Barramento Declarativo de Eventos sobre Concessão (`EventSubscriptionRecord`)

Para eliminar webhooks REST ponto-a-ponto quando eventos de domínio nascem espontaneamente em um produtor (ex.: `call.completed`, `message.created`, `campaign.finished`), o `BDIRouter` expõe quatro primitivas padrão sobre `mcp-bdi/1.0`:

- `bdi__subscribe`: Registra `EventSubscriptionRecord` vinculando `topic` (suporta glob como `message.*`), `subscriber_peer_id`, `publisher_peer_id` opcional, `tenant_id` opcional, `filters` de metadados/payload e um `InitiativeGrant` multi-uso (`single_use=False`).
- `bdi__unsubscribe`: Cancela imediatamente uma subscrição ativa pelo `subscription_id`.
- `bdi__list_subscriptions`: Lista subscrições ativas sem jamais expor `access_token`.
- `bdi__publish_event`: Publica um evento no Roteador, que valida a política `RoutePolicy`, o contrato `expected_output_schema` de cada assinante e realiza *fan-out* autenticado via iniciativa reversa (`X-BDI-Event-ID`, `X-BDI-Event-Topic`, `X-BDI-Event-Publisher`, `X-Tenant-Id`).

---

## 5. Diretrizes em Markdown para Implementação e Documentação por IAs

Qualquer agente de IA que implemente, audite ou porte esta especificação (`mcp-bdi/1.0`) para Python, TypeScript, Go ou Rust deve seguir este blueprint:

````markdown
# AI Conformance Blueprint — RFC-0001 (`mcp-bdi/1.0`)
Reference SDK: https://github.com/nexNation/FastMCP-BDI | Full Context: llms-full.txt

1. INSTALLATION (Python Reference Implementation):
   `uv add "fastmcp-bdi[redis] @ git+https://github.com/nexNation/FastMCP-BDI.git"`

2. PROTOCOL IMPLEMENTATION CHECKLIST:
   - Discovery: Serve `PeerCard` at `GET /.well-known/mcp-bdi.json` and public keys at `GET /.well-known/jwks.json`.
   - Grant Envelope: Validate `InitiativeGrant` against `spec/schemas/initiative-grant.schema.json`.
   - Handshake: Advertise & parse `capabilities.experimental["mcp.bdi"]` with graceful degradation when absent.
   - Reverse Transport: Send `Authorization: Bearer <access_token>`, `X-BDI-Grant-ID`, `X-BDI-Correlation-ID`, `X-BDI-Caller-Peer-ID`.
   - Zero-Trust Guard: Filter `tools/list` to `allowed_scopes`, enforce `single_use` atomicity, enforce `max_depth` anti-transitivity, and emit exact JSON-RPC error codes (`-32001`..`-32009`).

3. DOCUMENTATION CONTRACT:
   - Update JSON Schemas in `spec/schemas/`, `llms-full.txt`, and all 4 language docs (`EN`, `PT`, `ES`, `DE`) whenever protocol fields or error codes evolve.
````

