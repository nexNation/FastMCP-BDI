# Zero-Trust-Sicherheit & Anti-*Confused Deputy*

Wenn entfernte Knoten Rücksitzungen eröffnen dürfen, ist eine strikte Zero-Trust-Durchsetzung am Perimeter unerlässlich. `FastMCP-BDI` prüft Berechtigungen sowohl auf **kryptografischer JWT-Ebene** als auch in der **MCP-Middleware**.

---

## 1. Kryptografisches Token-Management (`BDITokenManager`)

Standardmäßig erzeugt jeder `FastMCPBDI`-Knoten ein asymmetrisches **Ed25519 (`EdDSA`)**-Schlüsselpaar und veröffentlicht seinen öffentlichen Prüfschlüssel unter `GET /.well-known/jwks.json`.

Unterstützte Modi:

- **Asymmetrisches Ed25519 (`EdDSA`, Standard):** Schnelle, kompakte Signaturen mit automatischem JWKS-Export.
- **Asymmetrisches RSA (`RS256`):** Vollständiger RFC-7517-RSA-JWKS-Export.
- **Shared Secret (`HS256`):** `BDITokenManager.with_shared_secret(...)` (erzwingt ≥ 32 Byte gemäß RFC 7518).
- **Externer IdP / OAuth2 (`jwks_url` oder `external_verifier`):** Direkte Anbindung an Keycloak, Auth0, Google Cloud IAM oder eigene OAuth2-Introspektion.

---

## 2. Dynamisches Least-Privilege-Filtering (`BDIScopeGuardMiddleware`)

Selbst wenn ein `FastMCPBDI`-Server **50 interne Tools** bereitstellt, gilt für einen Partner mit einem auf `["on_task_finished"]` beschränkten `InitiativeGrant`:

1. **Interne Tools bleiben unsichtbar:** `on_list_tools` filtert `tools/list` und gibt **ausschließlich** `on_task_finished` zurück.
2. **Aufrufe außerhalb des Scopes werden blockiert:** `on_call_tool` weist jeden unautorisierten Aufruf mit `-32003 BDI_SCOPE_FORBIDDEN` ab, bevor die Python-Funktion ausgeführt wird.
3. **Rückgabeverträge werden erzwungen:** Ist `expected_output_schema` gesetzt, wird die Nutzlast auf beiden Seiten gegen JSON Schema Draft 2020-12 geprüft (`-32007 BDI_CONTRACT_VIOLATION`).

---

## 3. Atomare Einmalnutzung & Vorzeitiger Widerruf

- **Replay-Schutz (`single_use=True`):** Nach dem ersten `tools/call` markiert `consume_if_single_use()` den Grant atomar als verbraucht (`SET key 1 EX ttl NX` in Redis). Jeder weitere Versuch schlägt sofort mit `-32004 BDI_GRANT_REVOKED` fehl.
- **Vorzeitiger Widerruf:** `await peer.revoke_issued_grant(grant_id)` entzieht eine Berechtigung sofort vor Ablauf der TTL.

---

## 4. Anti-Transitivität (`max_depth`)

Zum Schutz vor **Confused-Deputy**-Angriffen:

- `InitiativeGrant.max_depth` ist standardmäßig **`0`** (nur direkter Rückruf).
- Ein Aufruf von `subdelegate_grant()` bei `current_depth >= max_depth` wirft `DepthExceededError` (`-32006 BDI_DEPTH_EXCEEDED`).
- Bei `max_depth > 0` erzwingt `subdelegate_grant()` eine echte Teilmenge der erlaubten Scopes sowie `expires_at <= parent.expires_at`.

---

## 5. Framework-unabhängige ASGI-Perimeter-Middleware (`BDIASGIMiddleware` — `v0.2.0+`)

Um Produktivsysteme vor internen Framework-Änderungen zu schützen, stellt `fastmcp_bdi` zusätzlich `BDIASGIMiddleware` bereit: eine 100 % reine ASGI-HTTP/JSON-RPC-Middleware, die JWTs, `X-BDI-Grant-ID`, `allowed_scopes`, Widerrufe und `single_use` direkt auf Starlette- / FastAPI- / `mcp`-SDK-Ebene durchsetzt.

---

## 🤖 Markdown-Blueprint für KI-Agenten (Zero-Trust-Sicherheitsprüfung & Umsetzung)

````markdown
# KI-Aufgabe: Zero-Trust-Sicherheit in FastMCP-BDI durchsetzen
Kontext: https://nexNation.github.io/FastMCP-BDI/llms-full.txt

1. INSTALLATION:
   `fastmcp-bdi` (inkl. `pyjwt[crypto]`) per `uv add "fastmcp-bdi @ git+https://github.com/nexNation/FastMCP-BDI.git"` installieren.
2. SICHERHEITSREGELN:
   - Asymmetrisches `BDITokenManager.with_generated_ed25519()` (oder externe `jwks_url`) bevorzugen; bei `HS256` mindestens 32 Byte Schlüssellänge erzwingen.
   - Niemals `allowed_scopes=["*"]` in Produktion vergeben; exakte `@peer.callback_tool`-Namen angeben.
   - `single_use=True` für Einmal-Jobs aktivieren und `max_depth=0` belassen, sofern kein `subdelegate_grant()` nötig ist.
3. SICHERHEITSDOKUMENTATION:
   - `/.well-known/jwks.json`, TTL-Richtlinien, Widerruf (`revoke_issued_grant`) und `max_depth`-Grenzen in Markdown dokumentieren.
````
