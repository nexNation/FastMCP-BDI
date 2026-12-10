# Especificação do Protocolo (`RFC-0001: mcp-bdi/1.0`)

- **Identificador do Protocolo:** `mcp-bdi/1.0`
- **Chave Experimental MCP:** `capabilities.experimental["mcp.bdi"]`
- **Endpoints de Descoberta:** `/.well-known/mcp-bdi.json`, `/.well-known/jwks.json`

---

## 1. Manifesto `PeerCard` (`/.well-known/mcp-bdi.json`)

```json
{
  "protocol": "mcp-bdi/1.0",
  "peer_id": "omnichannel-core",
  "name": "Omnichannel Chat Gateway",
  "mcp_endpoint": "https://omni.internal/mcp",
  "supports_reverse_init": true,
  "supports_handshake_grant": true,
  "auth_algorithms": ["EdDSA"],
  "jwks_uri": "https://omni.internal/.well-known/jwks.json",
  "callback_tools": ["on_invoice_ready"]
}
```

---

## 2. Campos do Envelope `InitiativeGrant`

| Campo | Tipo | Obrigatório | Descrição |
|---|---|---|---|
| `grant_id` | `string` | Sim | Identificador único da concessão (`jti` do JWT). |
| `correlation_id` | `string` | Sim | Identificador transversal para rastrear árvores assíncronas. |
| `issuer_peer_id` | `string` | Sim | Identificador do nó emissor (`iss`). |
| `subject_peer_id` | `string \| null` | Não | Identificador do receptor autorizado (`sub`). |
| `callback_uri` | `string (URI)` | Sim | Endpoint Streamable HTTP MCP para sessões reversas. |
| `access_token` | `string (JWT)` | Sim | Token OAuth/JWT assinado autorizando o retorno. |
| `allowed_scopes` | `string[]` | Sim | Lista estrita de tools MCP liberadas no retorno. |
| `issued_at` | `string (ISO-8601)` | Sim | Timestamp UTC de emissão. |
| `expires_at` | `string (ISO-8601)` | Sim | Timestamp UTC limite do TTL. |
| `max_depth` | `integer >= 0` | Sim | Limite anti-transitividade (`0` = apenas retorno direto). |
| `current_depth` | `integer >= 0` | Sim | Profundidade atual na cadeia (`0` na origem). |
| `single_use` | `boolean` | Não | Consome automaticamente após um único `tools/call`. |
| `expected_output_schema` | `object \| null` | Não | JSON Schema Draft 2020-12 exigido nos argumentos de retorno. |
| `metadata` | `object` | Não | Dicionário opcional de metadados opacos. |

---

## 3. Headers HTTP na Sessão Reversa

Ao abrir uma sessão reversa via Streamable HTTP contra `callback_uri`, o cliente **DEVE** enviar:

```http
Authorization: Bearer <access_token>
X-BDI-Grant-ID: <grant_id>
X-BDI-Correlation-ID: <correlation_id>
X-BDI-Caller-Peer-ID: <caller_peer_id>
```

---

## 4. Extensão de Handshake (`capabilities.experimental["mcp.bdi"]`)

Nós BDI podem trocar metadados (e opcionalmente um `InitiativeGrant` inline) no `initialize`. Clientes MCP comuns omitem essa chave e acionam **Degradação Elegante** automaticamente.

---

## 5. Tools Reservadas do Roteador e Barramento de Eventos (`v0.2.0`)

- `bdi__register_grant`, `bdi__revoke_grant`, `bdi__grant_status` (Nó `FastMCPBDI`)
- `bdi__register_peer`, `bdi__list_peers`, `bdi__delegate` *(emite Proxy Grants selados via RFC 7516 `A256GCM` claim `bdi_jwe` quando `stateless_jwe=True`)*, `bdi__router_callback`, `bdi__revoke_route`
- `bdi__subscribe`, `bdi__unsubscribe`, `bdi__list_subscriptions`, `bdi__publish_event` (Barramento Declarativo Pub/Sub)

---

## 6. Códigos de Erro JSON-RPC Padronizados

| Código | Tipo de Erro | Significado |
|---|---|---|
| `-32001` | `BDI_INVALID_TOKEN` | Token ausente, malformado, assinatura inválida ou `aud` divergente. |
| `-32002` | `BDI_GRANT_EXPIRED` | O TTL da concessão (`exp` / `expires_at`) expirou. |
| `-32003` | `BDI_SCOPE_FORBIDDEN` | A tool invocada não pertence a `allowed_scopes`. |
| `-32004` | `BDI_GRANT_REVOKED` | Concessão revogada antecipadamente ou já consumida (`single_use`). |
| `-32005` | `BDI_GRANT_NOT_FOUND` | Nenhum grant ativo localizado para `grant_id`. |
| `-32006` | `BDI_DEPTH_EXCEEDED` | Sub-delegação excedeu `max_depth`. |
| `-32007` | `BDI_CONTRACT_VIOLATION` | Argumentos violaram `expected_output_schema`. |
| `-32008` | `BDI_ROUTE_FORBIDDEN` | Política do `BDIRouter` negou a rota solicitada. |
| `-32009` | `BDI_PEER_NOT_FOUND` | O `peer_id` de destino não está registrado no `BDIRouter`. |

---

## 🤖 Blueprint em Markdown para IAs (Conformidade com RFC-0001)

````markdown
# Tarefa para IA: Implementar ou Auditar Conformidade `mcp-bdi/1.0`
Schemas de Referência: https://github.com/nexNation/FastMCP-BDI/tree/main/spec/schemas

1. INSTALAÇÃO DE REFERÊNCIA (Python):
   `uv add "fastmcp-bdi @ git+https://github.com/nexNation/FastMCP-BDI.git"`
2. CONFORMIDADE DE PROTOCOLO:
   - Valide `PeerCard` (`/.well-known/mcp-bdi.json`), `InitiativeGrant` e `capabilities.experimental["mcp.bdi"]` contra os JSON Schemas Draft 2020-12.
   - Envie e valide `Authorization: Bearer <token>`, `X-BDI-Grant-ID`, `X-BDI-Correlation-ID` e `X-BDI-Caller-Peer-ID`.
   - Retorne os códigos JSON-RPC padronizados `-32001` a `-32009` em violações de escopo, TTL, rota ou contrato.
3. DOCUMENTAÇÃO:
   - Mantenha exemplos, JSON Schemas, `llms-full.txt` e páginas nos 4 idiomas (`EN`, `PT`, `ES`, `DE`) estritamente sincronizados.
````
