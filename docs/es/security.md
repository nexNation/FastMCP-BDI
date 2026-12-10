# Seguridad Zero-Trust y Anti-*Confused Deputy*

Permitir que nodos remotos abran sesiones inversas exige un control perimetral zero-trust estricto. `FastMCP-BDI` aplica autorización tanto en la **capa criptográfica JWT** como en el **middleware del protocolo MCP**.

---

## 1. Gestión Criptográfica de Tokens (`BDITokenManager`)

Por defecto, cada nodo `FastMCPBDI` genera un par de claves asimétricas **Ed25519 (`EdDSA`)** y publica su clave de verificación en `GET /.well-known/jwks.json`.

Modos admitidos:

- **Asimétrico Ed25519 (`EdDSA`, por defecto):** Firmas compactas y rápidas con exportación automática de JWKS.
- **Asimétrico RSA (`RS256`):** Exportación completa RFC 7517 RSA JWKS.
- **Secreto Compartido (`HS256`):** `BDITokenManager.with_shared_secret(...)` (exige ≥ 32 bytes según RFC 7518).
- **IdP Externo / OAuth2 (`jwks_url` o `external_verifier`):** Integración directa con Keycloak, Auth0, Google Cloud IAM o introspección OAuth2 personalizada.

---

## 2. Filtrado Dinámico de Mínimo Privilegio (`BDIScopeGuardMiddleware`)

Aunque un servidor `FastMCPBDI` exponga **50 herramientas internas**, un par autenticado con un token `InitiativeGrant` restringido a `["on_task_finished"]`:

1. **No descubre herramientas internas:** `on_list_tools` filtra `tools/list` y devuelve **únicamente** `on_task_finished`.
2. **No puede invocar herramientas fuera de alcance:** `on_call_tool` rechaza cualquier llamada no autorizada con `-32003 BDI_SCOPE_FORBIDDEN` antes de ejecutar la función Python.
3. **No puede violar contratos de salida:** Si el grant define `expected_output_schema`, los argumentos se validan contra JSON Schema Draft 2020-12 en ambos extremos (`-32007 BDI_CONTRACT_VIOLATION`).

---

## 3. Uso Único Atómico y Revocación Anticipada

- **Prevención de Replay (`single_use=True`):** Tras ejecutar su único `tools/call`, `consume_if_single_use()` marca el grant como consumido de forma atómica (`SET key 1 EX ttl NX` en Redis). Cualquier reintento falla con `-32004 BDI_GRANT_REVOKED`.
- **Revocación Anticipada:** `await peer.revoke_issued_grant(grant_id)` invalida la concesión al instante antes de que expire el TTL.

---

## 4. Anti-Transitividad (`max_depth`)

Para evitar la vulnerabilidad **Confused Deputy**:

- `InitiativeGrant.max_depth` vale **`0`** por defecto (solo retorno directo).
- Llamar a `subdelegate_grant()` cuando `current_depth >= max_depth` lanza `DepthExceededError` (`-32006 BDI_DEPTH_EXCEEDED`).
- Cuando `max_depth > 0`, `subdelegate_grant()` exige que los alcances hijos sean subconjunto estricto del padre y que `expires_at` no supere al padre.

---

## 5. Guardia Perimetral ASGI Independiente del Framework (`BDIASGIMiddleware` — `v0.2.0+`)

Para aislar despliegues en producción de cambios internos del framework, `fastmcp_bdi` incluye `BDIASGIMiddleware`: un middleware 100% ASGI puro (HTTP/JSON-RPC) que valida JWT, `X-BDI-Grant-ID`, `allowed_scopes`, revocaciones y consumo `single_use` directamente en Starlette / FastAPI / SDK oficial `mcp`.

---

## 🤖 Plantilla Markdown para IAs (Auditoría e Implementación Zero-Trust)

````markdown
# Tarea para IA: Aplicar Seguridad Zero-Trust en FastMCP-BDI
Contexto: https://nexNation.github.io/FastMCP-BDI/llms-full.txt

1. INSTALACIÓN:
   Instala `fastmcp-bdi` (`pyjwt[crypto]` incluido) con `uv add "fastmcp-bdi @ git+https://github.com/nexNation/FastMCP-BDI.git"`.
2. REGLAS DE SEGURIDAD:
   - Prefiere claves asimétricas `BDITokenManager.with_generated_ed25519()` (o `jwks_url` externo); si usas `HS256`, exige secretos >= 32 bytes.
   - Nunca emitas `allowed_scopes=["*"]` en producción; enumera los nombres exactos de `@peer.callback_tool`.
   - Activa `single_use=True` para trabajos únicos y mantén `max_depth=0` salvo que `subdelegate_grant()` sea explícitamente necesario.
3. DOCUMENTACIÓN DE SEGURIDAD:
   - Documenta `/.well-known/jwks.json`, políticas de TTL, revocación (`revoke_issued_grant`) y límites `max_depth`.
````
