# Protocol Specification (`RFC-0001: mcp-bdi/1.0`)

- **Protocol Identifier:** `mcp-bdi/1.0`
- **Experimental Capability Key:** `capabilities.experimental["mcp.bdi"]`
- **Discovery Endpoints:** `/.well-known/mcp-bdi.json`, `/.well-known/jwks.json`

---

## 1. `PeerCard` Discovery Schema (`/.well-known/mcp-bdi.json`)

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

## 2. `InitiativeGrant` Envelope Fields

| Field | Type | Required | Description |
|---|---|---|---|
| `grant_id` | `string` | Yes | Unique grant identifier bound to JWT `jti`. |
| `correlation_id` | `string` | Yes | Cross-peer trace identifier for async call trees. |
| `issuer_peer_id` | `string` | Yes | Identifier of the node issuing the grant (`iss`). |
| `subject_peer_id` | `string \| null` | No | Optional bound recipient `peer_id` (`sub`). |
| `callback_uri` | `string (URI)` | Yes | Streamable HTTP MCP endpoint for reverse sessions. |
| `access_token` | `string (JWT)` | Yes | Signed OAuth/JWT token authorizing reverse calls. |
| `allowed_scopes` | `string[]` | Yes | Non-empty allowlist of permitted MCP callback tools. |
| `issued_at` | `string (ISO-8601)` | Yes | UTC issuance timestamp. |
| `expires_at` | `string (ISO-8601)` | Yes | UTC expiration timestamp (TTL boundary). |
| `max_depth` | `integer >= 0` | Yes | Anti-transitivity limit (`0` = direct callback only). |
| `current_depth` | `integer >= 0` | Yes | Current delegation hop depth (`0` at origin). |
| `single_use` | `boolean` | No | Automatically consumes grant after one `tools/call`. |
| `expected_output_schema` | `object \| null` | No | Draft 2020-12 JSON Schema validated on callback arguments. |
| `metadata` | `object` | No | Optional opaque metadata dictionary. |

---

## 3. Reverse Session HTTP Headers

When initiating a reverse MCP session over Streamable HTTP against `callback_uri`, the caller **MUST** transmit:

```http
Authorization: Bearer <access_token>
X-BDI-Grant-ID: <grant_id>
X-BDI-Correlation-ID: <correlation_id>
X-BDI-Caller-Peer-ID: <caller_peer_id>
```

---

## 4. Handshake Extension (`capabilities.experimental["mcp.bdi"]`)

BDI peers MAY exchange capabilities (and optionally an inline `InitiativeGrant`) during the standard MCP `initialize` request. Standard MCP clients omit this key and trigger **Graceful Degradation** automatically.

```json
{
  "capabilities": {
    "experimental": {
      "mcp.bdi": {
        "version": "1.0",
        "peer_id": "voice-agent",
        "callback_uri": "https://voice.studio.internal/mcp",
        "supports_reverse_init": true,
        "grant": null
      }
    }
  }
}
```

---

## 5. Reserved Protocol Tools (`bdi__*`)

### Node Primitives (`FastMCPBDI`)

- `bdi__register_grant(grant)`: Validates and stores an inbound `InitiativeGrant`.
- `bdi__revoke_grant(grant_id)`: Revokes a grant early prior to TTL expiration.
- `bdi__grant_status(grant_id)`: Returns status (`active`, `revoked`, `not_found`) and remaining TTL.

### Router & Event Bus Primitives (`BDIRouter` — `v0.2.0`)

- `bdi__register_peer(peer_id, mcp_endpoint, name?, capabilities?, metadata?)`
- `bdi__list_peers(capability?)`
- `bdi__delegate(caller_peer_id, target_peer_id, target_tool, caller_grant, arguments?, ...)` *(mints RFC 7516 `A256GCM` `bdi_jwe` Sealed Proxy Grants when `stateless_jwe=True`)*
- `bdi__router_callback(payload, callback_tool?, proxy_grant_id?)`
- `bdi__revoke_route(proxy_grant_id)`
- `bdi__subscribe(topic, subscriber_grant, callback_tool?, subscriber_peer_id?, publisher_peer_id?, tenant_id?, filters?)`
- `bdi__unsubscribe(subscription_id)`
- `bdi__list_subscriptions(subscriber_peer_id?, tenant_id?)`
- `bdi__publish_event(topic, payload, publisher_peer_id?, tenant_id?, correlation_id?)`

---

## 6. Standardized JSON-RPC Error Codes

| Code | Error Type | Meaning |
|---|---|---|
| `-32001` | `BDI_INVALID_TOKEN` | Missing, malformed, or invalid JWT signature / `aud` mismatch. |
| `-32002` | `BDI_GRANT_EXPIRED` | Grant TTL (`exp` / `expires_at`) has elapsed. |
| `-32003` | `BDI_SCOPE_FORBIDDEN` | Invoked tool is outside the grant's `allowed_scopes`. |
| `-32004` | `BDI_GRANT_REVOKED` | Grant was revoked early or already consumed (`single_use`). |
| `-32005` | `BDI_GRANT_NOT_FOUND` | No active grant found for `grant_id`. |
| `-32006` | `BDI_DEPTH_EXCEEDED` | Sub-delegation exceeded `max_depth`. |
| `-32007` | `BDI_CONTRACT_VIOLATION` | Arguments violated `expected_output_schema`. |
| `-32008` | `BDI_ROUTE_FORBIDDEN` | `BDIRouter` policy denied the requested route. |
| `-32009` | `BDI_PEER_NOT_FOUND` | Target `peer_id` is not registered in `BDIRouter`. |

---

## 🤖 AI Agent Markdown Blueprint (RFC-0001 Protocol Conformance)

````markdown
# AI Task: Implement or Verify `mcp-bdi/1.0` Protocol Conformance
Reference Schemas: https://github.com/nexNation/FastMCP-BDI/tree/main/spec/schemas

1. REFERENCE INSTALLATION (Python):
   `uv add "fastmcp-bdi @ git+https://github.com/nexNation/FastMCP-BDI.git"`
2. WIRE CONFORMANCE:
   - Validate `PeerCard` (`/.well-known/mcp-bdi.json`), `InitiativeGrant`, and `capabilities.experimental["mcp.bdi"]` against Draft 2020-12 JSON Schemas.
   - Emit and parse `Authorization: Bearer <token>`, `X-BDI-Grant-ID`, `X-BDI-Correlation-ID`, and `X-BDI-Caller-Peer-ID`.
   - Return standardized JSON-RPC error codes `-32001` through `-32009` on policy, TTL, scope, or contract failures.
3. DOCUMENTATION:
   - Keep wire examples, JSON Schemas, `llms-full.txt`, and localized Markdown specs (`EN`, `PT`, `ES`, `DE`) strictly synchronized.
````
