# Protokoll-Spezifikation (`RFC-0001: mcp-bdi/1.0`)

- **Protokollkennung:** `mcp-bdi/1.0`
- **Experimenteller MCP-Schlüssel:** `capabilities.experimental["mcp.bdi"]`
- **Discovery-Endpunkte:** `/.well-known/mcp-bdi.json`, `/.well-known/jwks.json`

---

## 1. `PeerCard`-Schema (`/.well-known/mcp-bdi.json`)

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

## 2. Felder von `InitiativeGrant`

| Feld | Typ | Pflicht | Beschreibung |
|---|---|---|---|
| `grant_id` | `string` | Ja | Eindeutige Grant-ID, gebunden an den JWT-Claim `jti`. |
| `correlation_id` | `string` | Ja | Knotenübergreifende Trace-ID für asynchrone Aufrufbäume. |
| `issuer_peer_id` | `string` | Ja | Kennung des ausstellenden Knotens (`iss`). |
| `subject_peer_id` | `string \| null` | Nein | Optional gebundene Empfänger-`peer_id` (`sub`). |
| `callback_uri` | `string (URI)` | Ja | Streamable-HTTP-MCP-Endpunkt für Rücksitzungen. |
| `access_token` | `string (JWT)` | Ja | Signiertes OAuth/JWT-Token zur Autorisierung des Rückrufs. |
| `allowed_scopes` | `string[]` | Ja | Strikte Allowlist erlaubter MCP-Callback-Tools. |
| `issued_at` | `string (ISO-8601)` | Ja | UTC-Ausstellungszeitpunkt. |
| `expires_at` | `string (ISO-8601)` | Ja | UTC-Ablaufzeitpunkt (TTL-Grenze). |
| `max_depth` | `integer >= 0` | Ja | Anti-Transitivitätslimit (`0` = nur direkter Rückruf). |
| `current_depth` | `integer >= 0` | Ja | Aktuelle Delegierungstiefe (`0` am Ursprung). |
| `single_use` | `boolean` | Nein | Verbraucht den Grant automatisch nach einem `tools/call`. |
| `expected_output_schema` | `object \| null` | Nein | Draft-2020-12-JSON-Schema zur Prüfung der Callback-Argumente. |
| `metadata` | `object` | Nein | Optionales Wörterbuch für opake Metadaten. |

---

## 3. HTTP-Header bei Rücksitzungen

```http
Authorization: Bearer <access_token>
X-BDI-Grant-ID: <grant_id>
X-BDI-Correlation-ID: <correlation_id>
X-BDI-Caller-Peer-ID: <caller_peer_id>
```

---

## 4. Router- & Event-Bus-Primitive (`v0.2.0`)

- `bdi__register_grant`, `bdi__revoke_grant`, `bdi__grant_status` (`FastMCPBDI`-Knoten)
- `bdi__register_peer`, `bdi__list_peers`, `bdi__delegate` *(erstellt RFC 7516 `A256GCM` `bdi_jwe` Sealed Proxy Grants bei `stateless_jwe=True`)*, `bdi__router_callback`, `bdi__revoke_route`
- `bdi__subscribe`, `bdi__unsubscribe`, `bdi__list_subscriptions`, `bdi__publish_event` (Deklarativer Pub/Sub-Event-Bus)

---

## 5. Standardisierte JSON-RPC-Fehlercodes

| Code | Fehlertyp | Bedeutung |
|---|---|---|
| `-32001` | `BDI_INVALID_TOKEN` | Fehlendes, fehlerhaftes Token, ungültige Signatur oder `aud`-Konflikt. |
| `-32002` | `BDI_GRANT_EXPIRED` | Die TTL des Grants (`exp` / `expires_at`) ist abgelaufen. |
| `-32003` | `BDI_SCOPE_FORBIDDEN` | Aufgerufenes Tool liegt außerhalb von `allowed_scopes`. |
| `-32004` | `BDI_GRANT_REVOKED` | Grant wurde vorzeitig widerrufen oder bereits verbraucht (`single_use`). |
| `-32005` | `BDI_GRANT_NOT_FOUND` | Kein aktiver Grant für `grant_id` gefunden. |
| `-32006` | `BDI_DEPTH_EXCEEDED` | Unterdelegierung hat `max_depth` überschritten. |
| `-32007` | `BDI_CONTRACT_VIOLATION` | Argumente verletzen `expected_output_schema`. |
| `-32008` | `BDI_ROUTE_FORBIDDEN` | `BDIRouter`-Richtlinie hat die Route verweigert. |
| `-32009` | `BDI_PEER_NOT_FOUND` | Ziel-`peer_id` ist nicht im `BDIRouter` registriert. |

---

## 🤖 Markdown-Blueprint für KI-Agenten (RFC-0001-Protokollkonformität)

````markdown
# KI-Aufgabe: `mcp-bdi/1.0`-Protokollkonformität implementieren oder prüfen
Referenz-Schemas: https://github.com/nexNation/FastMCP-BDI/tree/main/spec/schemas

1. REFERENZINSTALLATION (Python):
   `uv add "fastmcp-bdi @ git+https://github.com/nexNation/FastMCP-BDI.git"`
2. PROTOKOLLKONFORMITÄT:
   - `PeerCard` (`/.well-known/mcp-bdi.json`), `InitiativeGrant` und `capabilities.experimental["mcp.bdi"]` gegen Draft-2020-12-JSON-Schemas validieren.
   - `Authorization: Bearer <token>`, `X-BDI-Grant-ID`, `X-BDI-Correlation-ID` und `X-BDI-Caller-Peer-ID` senden und prüfen.
   - Standardisierte JSON-RPC-Fehlercodes `-32001` bis `-32009` zurückgeben.
3. DOKUMENTATION:
   - JSON-Schemas, `llms-full.txt` und Spezifikationen in allen 4 Sprachen (`EN`, `PT`, `ES`, `DE`) synchron halten.
````
