# AGENTS.md — AI Agent Guide for FastMCP-BDI (`mcp-bdi/1.0`)

> **Target Audience:** Autonomous AI Coding Agents, IDE Assistants (Antigravity, Claude Code, Cursor, GitHub Copilot, Codex, Windsurf), and LLM Orchestrators.
> **Repository:** `https://github.com/nexNation/FastMCP-BDI`
> **Live Docs & LLM Index:** `https://nexNation.github.io/FastMCP-BDI/llms.txt` | `https://nexNation.github.io/FastMCP-BDI/llms-full.txt`

---

## 1. Mental Model (Read Before Writing Code)

- **What `fastmcp-bdi` solves:** Standard MCP has bidirectional messages *inside an open session*, **not** symmetric session initiation. `fastmcp-bdi` extends **FastMCP 4.2+** (`mcp>=2.3`) so a called server (AI agent or 100% deterministic service) can store a signed **`InitiativeGrant`** delivered at consumption time and later **assume session initiative** by opening a fresh, authenticated reverse Streamable HTTP MCP session back to the caller or a **`BDIRouter`**.
- **Do NOT invent custom HTTP webhook endpoints** when using `FastMCPBDI`. Both forward calls and reverse callbacks are 100% standard MCP `tools/call` operations guarded by `BDIScopeGuardMiddleware`.
- **Do NOT fork `fastmcp` internals.** Always subclass or instantiate `FastMCPBDI` (for peers) or `BDIRouter` (for hub-and-spoke session brokers).

---

## 2. AI Installation Playbook

When installing `fastmcp-bdi` into a user's Python (`>=3.11`) project:

```bash
# Preferred (uv)
uv add "fastmcp-bdi @ git+https://github.com/nexNation/FastMCP-BDI.git"

# With distributed Redis GrantStore support
uv add "fastmcp-bdi[redis] @ git+https://github.com/nexNation/FastMCP-BDI.git"

# When developing inside this repository
uv sync --all-extras --all-groups
```

### Required Environment & Runtime Assumptions

- Python `>=3.11` (`3.12+` recommended).
- Core dependencies installed automatically: `fastmcp>=4.2.0`, `pyjwt[crypto]>=2.9.0`, `jsonschema>=4.23.0`, `httpx2>=2.16.0`.
- Optional distributed store: `redis>=5.2.0` (`redis.asyncio`).

---

## 3. AI Implementation Patterns & Rules

### Pattern A: Direct Peer-to-Peer Bidirectional Initiative

1. **Instantiate `FastMCPBDI`** with a stable `peer_id` and `public_uri` (ending in `/mcp`).
2. **Decorate reverse receiver tools with `@peer.callback_tool`** (not just `@peer.tool`) so they are advertised in `GET /.well-known/mcp-bdi.json` (`PeerCard.callback_tools`).
3. **Mint a grant at consumption time** via `await caller.issue_grant(...)` with minimal `allowed_scopes`, explicit `ttl_seconds`, `single_use=True` (for one-shot jobs), and `expected_output_schema` (JSON Schema Draft 2020-12) whenever output structure matters.
4. **Register the grant on the worker** via `await worker.register_inbound_grant(grant)` (inside a starter tool) or remotely via the built-in MCP tool `bdi__register_grant` / inline `initialize` capability `capabilities.experimental["mcp.bdi"]`.
5. **Invert initiative asynchronously** when the background task finishes using `await worker.initiate_reverse_call(grant_id, "callback_tool_name", payload_dict)`.

```python
from typing import Any
import asyncio
from fastmcp_bdi import FastMCPBDI

caller = FastMCPBDI("Caller", peer_id="caller-node", public_uri="https://caller.internal/mcp")
worker = FastMCPBDI("Worker", peer_id="worker-node", public_uri="https://worker.internal/mcp")

@caller.callback_tool
async def on_task_done(task_id: str, result_uri: str) -> dict[str, str]:
    return {"ack": task_id, "uri": result_uri}

@worker.tool
async def start_heavy_job(task_id: str, grant: dict[str, Any]) -> dict[str, str]:
    reg = await worker.register_inbound_grant(grant)

    async def _bg() -> None:
        await asyncio.sleep(1.0)
        await worker.initiate_reverse_call(
            grant_id=reg.grant_id,
            target_tool="on_task_done",
            arguments={"task_id": task_id, "result_uri": f"https://files.internal/{task_id}.json"},
        )

    asyncio.create_task(_bg())
    return {"status": "accepted", "grant_id": reg.grant_id}
```

### Pattern B: Multi-Node Hub-and-Spoke via `BDIRouter` (Zero-Redis Stateless JWE + Pluggable Stores)

Use `BDIRouter` whenever:
- Callers have tight latency budgets (e.g., Voice Telephony, live Chat Omnichannel) and workers run heavy jobs (e.g., AutoCAD, video/PDF pipelines, scrapers).
- Workers run behind NAT and must not learn caller private endpoints or original tokens.
- Centralized ACL governance (`ACLRoutePolicy`), declarative event pub/sub (`bdi__subscribe` / `bdi__publish_event`), and `correlation_id` audit trails are required.
- **Zero-Infra by default (`v0.2.0+`):** `BDIRouter(..., stateless_jwe=True, sealing_secret="...")` seals `MediatedRouteRecord` inside the Proxy Grant JWT using **RFC 7516 JWE (`A256GCM`)** (`RouteSealer`), surviving cold restarts and serverless multi-replica scaling **without Redis**! When local or cloud KV persistence is needed, plug `KeyValueGrantStore.from_filetree("./.bdi_state")` (100% pure Python via FastMCP's `py-key-value-aio` — or any of its 20+ backends like Firestore, DynamoDB, Postgres, Valkey, Redis) or `SQLiteGrantStore`.
- **Framework Decoupling:** Use `BDIASGIMiddleware` when protecting raw Starlette, FastAPI, or official Anthropic `mcp` SDK ASGI apps without relying on FastMCP internal middleware hooks.

```python
from fastmcp_bdi import ACLRoutePolicy, BDIRouter, KeyValueGrantStore

router = BDIRouter(
    "Mesh-Router",
    peer_id="mesh-router",
    public_uri="https://router.internal/mcp",
    stateless_jwe=True,
    sealing_secret="your-32-byte-cluster-sealing-secret",
    store=KeyValueGrantStore.from_filetree("./.bdi_state"),  # or MemoryGrantStore / RedisGrantStore
    policy=ACLRoutePolicy({
        "voice-agent": {"autocad-agent": {"generate_floorplan"}},
    }),
)

# Worker callbacks routed through BDIRouter ALWAYS call `bdi__router_callback`:
# await autocad_agent.initiate_reverse_call(
#     grant_id=proxy_grant_id,
#     target_tool="bdi__router_callback",
#     arguments={"callback_tool": "deliver_floorplan", "payload": {...}},
# )
```

### Pattern C: Fast Zero-Port Integration Testing (`VirtualBDIMesh`)

**CRITICAL RULE FOR AI AGENTS:** Never bind random localhost TCP ports or spawn `uvicorn` subprocesses in unit/integration tests unless testing OS sockets specifically. Always use `VirtualBDIMesh`:

```python
from fastmcp_bdi.testing import VirtualBDIMesh

async with VirtualBDIMesh(router, caller, worker) as mesh:
    # Full Streamable HTTP + Starlette lifespans + JWT Bearer headers run in-memory in <20ms!
    ...
```

---

## 4. Mandatory Security Invariants (Never Violate)

1. **Least Privilege:** Never pass `allowed_scopes=["*"]` in production grants; list exact callback tool names.
2. **Anti-Transitivity:** Leave `max_depth=0` unless multi-hop sub-delegation (`A -> B -> C`) is explicitly required. When `max_depth > 0`, always derive child grants via `await peer.subdelegate_grant(...)`.
3. **HMAC Key Length:** When using `BDITokenManager.with_shared_secret(secret)`, `secret` MUST be at least 32 bytes (RFC 7518). Prefer default asymmetric `EdDSA` (`Ed25519`) with `/.well-known/jwks.json`.
4. **Never log or commit raw `access_token` values** or `.env` credentials.

---

## 5. AI Documentation & Localization Rules

Whenever an AI agent adds or modifies features, public APIs, or protocol rules in this repository, it **MUST** keep documentation synchronized across all artifacts:

1. **Specification & Schemas:** Update `spec/RFC-0001-BDI-v1.md` and `spec/schemas/*.schema.json` if protocol fields or error codes (`-32001`..`-32009`) change.
2. **4-Language Parity (`EN`, `PT`, `ES`, `DE`):**
   - Root READMEs: `README.md` (EN), `README.pt-BR.md` (PT), `README.es.md` (ES), `README.de.md` (DE).
   - MkDocs site: `docs/en/`, `docs/pt/`, `docs/es/`, `docs/de/` (matching filenames and headings).
   - Navigation translations in `mkdocs.yml` (`nav` + `plugins.i18n.languages[*].nav_translations`).
3. **LLM Context Indexes:** Update `docs/en/llms.txt`, `docs/en/llms-full.txt`, and root `llms.txt` / `llms-full.txt` when adding pages or changing core APIs.
4. **Verification Gate Before Commit:**
   ```bash
   uv run ruff check src tests examples
   uv run pytest -v
   uv run mkdocs build --strict
   ```
