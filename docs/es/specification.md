# Especificación del Protocolo (`RFC-0001: mcp-bdi/1.0`)

- **Identificador del Protocolo:** `mcp-bdi/1.0`
- **Clave Experimental MCP:** `capabilities.experimental["mcp.bdi"]`
- **Endpoints de Descubrimiento:** `/.well-known/mcp-bdi.json`, `/.well-known/jwks.json`

---

## 1. Esquema `PeerCard` (`/.well-known/mcp-bdi.json`)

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

## 2. Campos de `InitiativeGrant`

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `grant_id` | `string` | Sí | Identificador único vinculado al claim `jti` del JWT. |
| `correlation_id` | `string` | Sí | Identificador transversal para árboles de llamadas asíncronas. |
| `issuer_peer_id` | `string` | Sí | Identificador del nodo emisor (`iss`). |
| `subject_peer_id` | `string \| null` | No | Identificador opcional del receptor autorizado (`sub`). |
| `callback_uri` | `string (URI)` | Sí | Endpoint Streamable HTTP MCP para sesiones inversas. |
| `access_token` | `string (JWT)` | Sí | Token OAuth/JWT firmado que autoriza el retorno. |
| `allowed_scopes` | `string[]` | Sí | Lista estricta de herramientas MCP permitidas en el retorno. |
| `issued_at` | `string (ISO-8601)` | Sí | Marca de tiempo UTC de emisión. |
| `expires_at` | `string (ISO-8601)` | Sí | Marca de tiempo UTC de expiración (TTL). |
| `max_depth` | `integer >= 0` | Sí | Límite anti-transitividad (`0` = solo retorno directo). |
| `current_depth` | `integer >= 0` | Sí | Profundidad actual de delegación (`0` en el origen). |
| `single_use` | `boolean` | No | Consume automáticamente el grant tras un `tools/call`. |
| `expected_output_schema` | `object \| null` | No | JSON Schema Draft 2020-12 validado en los argumentos de retorno. |
| `metadata` | `object` | No | Diccionario opcional de metadatos opacos. |

---

## 3. Cabeceras HTTP en la Sesión Inversa

```http
Authorization: Bearer <access_token>
X-BDI-Grant-ID: <grant_id>
X-BDI-Correlation-ID: <correlation_id>
X-BDI-Caller-Peer-ID: <caller_peer_id>
```

---

## 4. Primitivas del Router y Bus de Eventos (`v0.2.0`)

- `bdi__register_grant`, `bdi__revoke_grant`, `bdi__grant_status` (Nodo `FastMCPBDI`)
- `bdi__register_peer`, `bdi__list_peers`, `bdi__delegate` *(emite Proxy Grants cifrados con RFC 7516 `A256GCM` claim `bdi_jwe` cuando `stateless_jwe=True`)*, `bdi__router_callback`, `bdi__revoke_route`
- `bdi__subscribe`, `bdi__unsubscribe`, `bdi__list_subscriptions`, `bdi__publish_event` (Bus Declarativo Pub/Sub)

---

## 5. Códigos de Error JSON-RPC Estandarizados

| Código | Tipo de Error | Significado |
|---|---|---|
| `-32001` | `BDI_INVALID_TOKEN` | Token ausente, malformado, firma inválida o `aud` no coincidente. |
| `-32002` | `BDI_GRANT_EXPIRED` | El TTL de la concesión (`exp` / `expires_at`) ha expirado. |
| `-32003` | `BDI_SCOPE_FORBIDDEN` | La herramienta invocada no pertenece a `allowed_scopes`. |
| `-32004` | `BDI_GRANT_REVOKED` | Concesión revocada anticipadamente o ya consumida (`single_use`). |
| `-32005` | `BDI_GRANT_NOT_FOUND` | No existe grant activo para `grant_id`. |
| `-32006` | `BDI_DEPTH_EXCEEDED` | La subdelegación superó `max_depth`. |
| `-32007` | `BDI_CONTRACT_VIOLATION` | Los argumentos violaron `expected_output_schema`. |
| `-32008` | `BDI_ROUTE_FORBIDDEN` | La política de `BDIRouter` denegó la ruta solicitada. |
| `-32009` | `BDI_PEER_NOT_FOUND` | El `peer_id` de destino no está registrado en `BDIRouter`. |

---

## 🤖 Plantilla Markdown para IAs (Conformidad con RFC-0001)

````markdown
# Tarea para IA: Implementar o Auditar Conformidad `mcp-bdi/1.0`
Esquemas de Referencia: https://github.com/nexNation/FastMCP-BDI/tree/main/spec/schemas

1. INSTALACIÓN DE REFERENCIA (Python):
   `uv add "fastmcp-bdi @ git+https://github.com/nexNation/FastMCP-BDI.git"`
2. CONFORMIDAD DE PROTOCOLO:
   - Valida `PeerCard` (`/.well-known/mcp-bdi.json`), `InitiativeGrant` y `capabilities.experimental["mcp.bdi"]` contra los JSON Schemas Draft 2020-12.
   - Transmite y verifica `Authorization: Bearer <token>`, `X-BDI-Grant-ID`, `X-BDI-Correlation-ID` y `X-BDI-Caller-Peer-ID`.
   - Devuelve los códigos JSON-RPC estandarizados `-32001` a `-32009`.
3. DOCUMENTACIÓN:
   - Mantén sincronizados los JSON Schemas, `llms-full.txt` y las especificaciones en los 4 idiomas (`EN`, `PT`, `ES`, `DE`).
````
