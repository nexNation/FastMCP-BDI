# Zero-Trust Security & Anti-*Confused Deputy*

Allowing remote peers to open reverse sessions requires strict zero-trust perimeter enforcement. `FastMCP-BDI` enforces authorization at both the **transport/JWT layer** and the **MCP protocol middleware layer**.

---

## 1. Cryptographic Token Management (`BDITokenManager`)

By default, every `FastMCPBDI` node generates an ephemeral **Ed25519 (`EdDSA`)** asymmetric keypair and publishes its public verification key at `GET /.well-known/jwks.json`.

Supported modes:

- **Ed25519 Asymmetric (`EdDSA`, default):** Fast, compact signatures with public JWKS export.
- **RSA Asymmetric (`RS256`):** Full RFC 7517 RSA JWKS export.
- **Shared Secret (`HS256`):** `BDITokenManager.with_shared_secret(...)` (enforces ≥ 32-byte keys per RFC 7518).
- **External IdP / OAuth2 (`jwks_url` or `external_verifier`):** Plug directly into Keycloak, Auth0, Google Cloud IAM, or custom OAuth2 Token Introspection.

### Encoded JWT Claims

Every BDI `access_token` binds authorization strictly to the originating grant:

- `iss`: Issuer `peer_id`
- `sub`: Authorized recipient `subject_peer_id`
- `aud`: Target `peer_id` where the token is valid (prevents cross-node token replay)
- `jti`: Unique `grant_id` (matched against `X-BDI-Grant-ID` HTTP header)
- `exp` / `iat`: Strict numeric UTC TTL bounds
- `scope`: Space-delimited list of authorized MCP callback tools
- `bdi_corr`: End-to-end `correlation_id`
- `bdi_max_depth` / `bdi_depth`: Delegation hop counters

---

## 2. Dynamic Least-Privilege Filtering (`BDIScopeGuardMiddleware`)

Even if a `FastMCPBDI` server exposes **50 internal tools**, a peer connecting with a reverse `InitiativeGrant` token scoped to `["on_task_finished"]`:

1. **Cannot discover internal tools:** `on_list_tools` intercepts `tools/list` and returns **only** `on_task_finished`.
2. **Cannot invoke out-of-scope tools:** `on_call_tool` blocks any call outside `allowed_scopes` (including administrative `bdi__*` tools) with JSON-RPC error `-32003 BDI_SCOPE_FORBIDDEN` before the Python function ever runs.
3. **Cannot violate payload contracts:** If the grant was issued with `expected_output_schema`, both the caller before sending and the server before executing validate arguments against Draft 2020-12 JSON Schema (`-32007 BDI_CONTRACT_VIOLATION`).

---

## 3. Atomic Single-Use & Early Revocation

- **Replay Prevention (`single_use=True`):** Once a single-use grant executes its authorized `tools/call`, `GrantStore.consume_if_single_use()` atomically marks it consumed (using `SET key 1 EX ttl NX` on Redis). Any second `tools/call` attempt with the same JWT fails immediately with `-32004 BDI_GRANT_REVOKED`.
- **Early Revocation:** If a customer hangs up or a job is cancelled before TTL expiry, `await peer.revoke_issued_grant(grant_id)` immediately invalidates the grant.

---

## 4. Anti-Transitivity (`max_depth`)

To prevent the classic **Confused Deputy** vulnerability (where Peer A grants callback authority to Peer B, and Peer B secretly passes that authority to untrusted Peer C):

- `InitiativeGrant.max_depth` defaults to **`0`** (direct return only).
- Calling `await peer_b.subdelegate_grant(grant_id, ...)` when `current_depth >= max_depth` raises `DepthExceededError` (`-32006 BDI_DEPTH_EXCEEDED`).
- When `max_depth > 0` is explicitly granted, `subdelegate_grant()` enforces:
  - `child.current_depth == parent.current_depth + 1`
  - `set(child.allowed_scopes) <= set(parent.allowed_scopes)` (no privilege escalation)
  - `child.expires_at <= parent.expires_at` (no TTL extension)

---

## 5. Framework-Independent ASGI Perimeter Guard (`BDIASGIMiddleware` — `v0.2.0+`)

To insulate production deployments from upstream framework internals, `fastmcp_bdi` also provides `BDIASGIMiddleware`: a 100% pure ASGI HTTP/JSON-RPC middleware that verifies JWTs, `X-BDI-Grant-ID`, `allowed_scopes`, revocations, and `single_use` consumption directly at the Starlette/FastAPI/Anthropic `mcp` SDK boundary without relying on FastMCP internal middleware classes.

---

## 🤖 AI Agent Markdown Blueprint (Zero-Trust Security Audit & Implementation)

````markdown
# AI Task: Enforce FastMCP-BDI Zero-Trust Security
Context: https://nexNation.github.io/FastMCP-BDI/llms-full.txt

1. INSTALLATION:
   Ensure `fastmcp-bdi` (`pyjwt[crypto]` included) is installed via `uv add "fastmcp-bdi @ git+https://github.com/nexNation/FastMCP-BDI.git"`.
2. SECURITY IMPLEMENTATION RULES:
   - Prefer asymmetric `BDITokenManager.with_generated_ed25519()` (or external `jwks_url`) over shared secrets; if using `HS256`, enforce >= 32-byte secrets.
   - Never issue `allowed_scopes=["*"]` in production; enumerate exact `@peer.callback_tool` names.
   - Set `single_use=True` for one-shot callbacks and keep `max_depth=0` unless multi-hop `subdelegate_grant()` is explicitly required.
3. SECURITY DOCUMENTATION:
   - Document `/.well-known/jwks.json`, TTL policies, revocation triggers (`revoke_issued_grant`), and `max_depth` limits in your security Markdown docs.
````
