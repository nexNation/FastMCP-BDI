<div align="center">

# ⚡ FastMCP-BDI

### **Bidirectional Initiative Protocol (`mcp-bdi/1.0`) for FastMCP 4.2+**

*The missing link between the **Model Context Protocol (MCP)** and **Agent-to-Agent (A2A)** autonomy — turning passive MCP servers into symmetric peers capable of assuming session initiative, powered by consumption-time return contracts, zero-trust OAuth/JWT scopes, and domain-agnostic multi-peer routing.*

<p>
  <strong>🌐 Language:</strong>
  <b>English</b> ·
  <a href="./README.pt-BR.md">Português (BR)</a> ·
  <a href="./README.es.md">Español</a> ·
  <a href="./README.de.md">Deutsch</a>
  &nbsp;|&nbsp;
  <strong>📖 Docs Site:</strong>
  <a href="https://nexnation.github.io/FastMCP-BDI/">EN</a> ·
  <a href="https://nexnation.github.io/FastMCP-BDI/pt/">PT</a> ·
  <a href="https://nexnation.github.io/FastMCP-BDI/es/">ES</a> ·
  <a href="https://nexnation.github.io/FastMCP-BDI/de/">DE</a>
  &nbsp;|&nbsp;
  <strong>📂 Repo Docs:</strong>
  <a href="./docs/README.md">Index</a>
</p>

[![Release](https://img.shields.io/badge/release-v0.2.0-EC4899?style=for-the-badge)](https://github.com/nexNation/FastMCP-BDI/releases/tag/v0.2.0)
[![Protocol](https://img.shields.io/badge/protocol-mcp--bdi%2F1.0-7C3AED?style=for-the-badge)](./spec/RFC-0001-BDI-v1.md)
[![FastMCP](https://img.shields.io/badge/FastMCP-4.2%2B-0EA5E9?style=for-the-badge)](https://github.com/PrefectHQ/fastmcp)
[![Python](https://img.shields.io/badge/Python-3.11%2B-2563EB?style=for-the-badge&logo=python&logoColor=white)](./pyproject.toml)
[![Security](https://img.shields.io/badge/Zero--Trust-OAuth%20%2F%20Ed25519%20JWT-10B981?style=for-the-badge)](./docs/en/security.md)
[![License](https://img.shields.io/badge/License-Apache_2.0-F59E0B?style=for-the-badge)](./LICENSE)

</div>

---

## ✨ What's New in `v0.2.0` — Zero-Redis Architecture & Framework Decoupling

- **🔐 Stateless Sealed JWE Router (`RouteSealer` — RFC 7516 `A256GCM`):** `BDIRouter(..., stateless_jwe=True)` encrypts and authenticates `MediatedRouteRecord` inside the Proxy Grant JWT itself (`bdi_jwe`). Workers remain 100% blind to caller private URLs/tokens, while `BDIRouter` survives cold restarts and scales across 50+ serverless replicas (Cloud Run / Kubernetes / Lambda) **with zero Redis and zero database required**.
- **🗄️ `KeyValueGrantStore` (20+ Native Backends via FastMCP `py-key-value-aio`):** Includes **`KeyValueGrantStore.from_filetree("./.bdi_state")`** (100% pure-Python persistent disk store with native TTL, zero C daemons) plus drop-in compatibility with Firestore, DynamoDB, PostgreSQL, S3, Valkey, Vault, `SQLiteGrantStore`, and `RedisGrantStore`.
- **📡 Declarative Event Bus (`bdi__subscribe` / `bdi__publish_event`):** Grant-backed pub/sub with glob topics (`message.*`), multi-tenant isolation (`tenant_id`), payload filters, and multi-subscriber fan-out replacing static REST webhooks.
- **🛡️ Pure `BDIASGIMiddleware` & Canary CI:** Framework-independent ASGI JSON-RPC perimeter guard protecting raw Starlette, FastAPI, or official Anthropic `mcp` SDK apps without coupling to FastMCP internal middleware classes (`fastmcp>=4.2.0,<5.0.0`).

---

## 🚀 Why FastMCP-BDI?

Standard **MCP** supports bidirectional JSON-RPC 2.0 *messaging* while a transport connection stays open, yet suffers from a fundamental architectural limitation: **session initiative is strictly asymmetric**.

> In pure MCP, a server never wakes up on its own to initiate a conversation with its caller. If an HTTP session closes or a job takes 40 minutes (rendering an AutoCAD floorplan, running a banking batch, completing deep web research, or awaiting human approval), the called node has no native, standardized, authenticated way to **assume the initiative** and call back.

**FastMCP-BDI** brings **Symmetric Session Initiative** without inventing a proprietary wire format and without forking FastMCP internals:

1. **Return Contract at Consumption Time (`InitiativeGrant`):** When calling a service or agent, the consumer delivers a signed **Reverse Initiative Grant** carrying a callback endpoint, a short-lived OAuth/JWT token with TTL, an explicit allowlist of callback tools, and an optional `expected_output_schema`.
2. **Full Time & Connection Decoupling:** The target node returns an ACK in milliseconds and releases the connection. Seconds or hours later, **roles invert**: the target spins up an authenticated MCP client, opens a fresh session against the caller (or Router), and fulfills the return contract.
3. **100% AI-Agnostic (Hybrid Deterministic + Agentic Bus):** A purely deterministic system with zero LLMs (such as an **Omnichannel Chat Gateway**, **ERP**, or **Billing Batch Worker**) speaks the exact same contractual language as a **Voice Telephony Agent** or an **Engineering CAD Agent**. Zero hardcoded webhook URLs, zero duplicated integration stacks.
4. **100% Backwards-Compatible (Graceful Degradation):** Any standard MCP client (Claude Desktop, Cursor, IDEs, official MCP SDKs) connects to a `FastMCPBDI` node seamlessly without breaking.

---

## 📊 Standard MCP vs. Legacy Webhooks vs. FastMCP-BDI

| Capability | Standard MCP | Legacy REST Webhooks | **FastMCP-BDI (`mcp-bdi/1.0`)** |
|---|:---:|:---:|:---:|
| Automatic schema discovery (`tools/list`) | ✅ | ❌ | ✅ **(Dynamically filtered by token!)** |
| Autonomous initiative after session closes | ❌ | ✅ | ✅ |
| Zero hardcoded URLs (callback delivered on call) | ❌ | ❌ *(static registration)* | ✅ **(Ephemeral `InitiativeGrant`)** |
| Return contract validated by JSON Schema | ❌ | ❌ *(manual)* | ✅ **(`expected_output_schema`)** |
| Per-task OAuth/JWT scopes, TTL & single-use | ❌ | ❌ *(static shared secret)* | ✅ **(Ed25519 / RS256 / HS256 / JWKS)** |
| Anti-transitivity depth control (`max_depth`) | ❌ | ❌ | ✅ **(Anti-*Confused Deputy*)** |
| Central router with NAT isolation (`BDIRouter`) | ❌ | ❌ | ✅ **(Stateless JWE `A256GCM` — Zero Redis needed!)** |
| Declarative Pub/Sub Event Bus (`bdi__subscribe`) | ❌ | ❌ *(point-to-point)* | ✅ **(Multi-subscriber fan-out + filters)** |
| Pluggable Persistence (`AsyncKeyValue` / `FileTree` / `Redis`) | ❌ | ❌ | ✅ **(20+ backends via FastMCP `py-key-value-aio`)** |
| Framework-independent pure ASGI guard | ❌ | ❌ | ✅ **(`BDIASGIMiddleware` + `<5.0.0` SemVer)** |

---

## 🏗️ How It Works

### 1. Peer-to-Peer Symmetric Initiative Inversion

```mermaid
sequenceDiagram
    autonumber
    participant A as Peer A (Omnichannel / Voice Agent)
    participant B as Peer B (Billing Worker / AutoCAD)

    Note over A: Mints InitiativeGrant (Ed25519 JWT)<br/>allowed_scopes=["on_job_ready"], TTL=30m
    A->>B: tools/call("enqueue_job", payload + grant)
    B-->>A: Immediate ACK {"status": "queued"} (Session closed!)

    Note over B: Heavy async processing<br/>(seconds, minutes, or hours...)

    Note over B: Validates expected_output_schema locally<br/>and INVERTS SESSION INITIATIVE!
    B->>A: Opens new MCP session (Bearer <grant_token>)
    Note over A: BDIScopeGuardMiddleware:<br/>1. Verifies JWT, TTL, aud & revocation<br/>2. Hides internal tools on tools/list<br/>3. Atomically consumes single_use grant
    B->>A: tools/call("on_job_ready", validated_result)
    A-->>B: {"delivery_status": "ok"}
```

### 2. Hub-and-Spoke Mesh with `BDIRouter`

When nodes have opposite latency profiles or sit behind NAT — e.g., a **Voice Telephony Agent** responding in milliseconds and an **AutoCAD Workstation** running locally for minutes — **`BDIRouter`** acts as a zero-trust Session Broker:

```mermaid
flowchart LR
    V["📞 Voice Agent<br/>(Low Latency)"]
    O["💬 Omnichannel Chat<br/>(100% Deterministic)"]
    R{{"🛡️ BDIRouter (v0.2)<br/>Stateless JWE A256GCM<br/>FileTree / 20+ KV Stores"}}
    C["📐 AutoCAD Agent<br/>(Behind NAT / Long Task)"]
    W["⚙️ Billing Worker<br/>(Batch Processing)"]

    V -- "1. bdi__delegate + Grant" --> R
    O -- "1. bdi__delegate + Grant" --> R
    R -- "2. Proxy Grant (points only to Router)" --> C
    R -- "2. Proxy Grant (points only to Router)" --> W
    C -. "3. Reverse Initiative (bdi__router_callback)" .-> R
    W -. "3. Reverse Initiative (bdi__router_callback)" .-> R
    R -. "4. Validated relay to caller callback" .-> V
    R -. "4. Validated relay to caller callback" .-> O
```

---

## ⚡ Quick Start

```bash
git clone https://github.com/nexNation/FastMCP-BDI.git
cd FastMCP-BDI
uv sync --all-extras
```

```python
import asyncio
from fastmcp_bdi import FastMCPBDI
from fastmcp_bdi.testing import VirtualBDIMesh

async def demo():
    omni = FastMCPBDI("Omnichannel", peer_id="omni-core", public_uri="http://omni.local/mcp")

    @omni.tool
    async def internal_admin_reset() -> str:
        """Internal tool: 100% INVISIBLE to BDI Grant tokens!"""
        return "reset"

    @omni.callback_tool
    async def on_invoice_ready(ticket_id: str, pdf_url: str) -> dict[str, str]:
        print(f"✅ Invoice delivered for {ticket_id}: {pdf_url}")
        return {"status": "delivered"}

    worker = FastMCPBDI("BillingWorker", peer_id="billing-01", public_uri="http://billing.local/mcp")

    async with VirtualBDIMesh(omni, worker):
        grant = await omni.issue_grant(
            allowed_scopes=["on_invoice_ready"],
            subject_peer_id="billing-01",
            ttl_seconds=600,
            single_use=True,
            expected_output_schema={
                "type": "object",
                "required": ["ticket_id", "pdf_url"],
                "properties": {
                    "ticket_id": {"type": "string"},
                    "pdf_url": {"type": "string", "pattern": "^https://"},
                },
            },
        )

        await worker.register_inbound_grant(grant)

        # Later, the worker ASSUMES INITIATIVE and opens a reverse MCP session:
        ack = await worker.initiate_reverse_call(
            grant_id=grant.grant_id,
            target_tool="on_invoice_ready",
            arguments={"ticket_id": "TKT-9042", "pdf_url": "https://cdn.local/9042.pdf"},
        )
        print("Caller response:", ack)

asyncio.run(demo())
```

### Zero-Redis Stateless `BDIRouter` + 100% Pure-Python Persistence (`v0.2.0`)

```python
from fastmcp_bdi import ACLRoutePolicy, BDIRouter, KeyValueGrantStore

router = BDIRouter(
    "Studio-Mesh-Router",
    peer_id="studio-router",
    public_uri="https://router.studio.internal/mcp",
    stateless_jwe=True,  # RFC 7516 A256GCM sealed routes -> survives restarts with zero Redis!
    sealing_secret="cluster-wide-32-byte-jwe-sealing-secret",
    store=KeyValueGrantStore.from_filetree("./.bdi_state"),  # 100% pure Python (or Firestore/Postgres/Redis)
    policy=ACLRoutePolicy({
        "voice-agent": {"autocad-agent": {"generate_floorplan"}},
    }),
)

app = router.http_app(path="/mcp")
```

---

## 🛡️ Zero-Trust Security (Anti-*Confused Deputy*)

- **Open Discovery & Asymmetric JWKS:** Every node serves `GET /.well-known/mcp-bdi.json` (`PeerCard`) and `GET /.well-known/jwks.json` (RFC 7517 `Ed25519` / `RSA` public keys).
- **Dynamic Least Privilege (`tools/list`):** Callers authenticated with a BDI Grant token **only see** the tools authorized in `allowed_scopes`.
- **Atomic `single_use` Protection:** Redis (`SET NX EX`) and in-memory locks prevent replay attacks even under concurrency.
- **Anti-Transitivity (`max_depth`):** Defaults to `max_depth=0` (Node B can call back Node A, but cannot pass that authority to Node C). When `max_depth > 0`, `subdelegate_grant()` enforces strict scope subsetting and TTL ceilings.

---

## 🧪 Run Tests & Examples

```bash
uv run pytest -v
uv run python examples/deterministic_omnichannel.py
uv run python examples/studio_router_mesh.py
```

---

## 🤖 AI-Native Installation, Implementation & Documentation Blueprint

This repository ships with [`AGENTS.md`](./AGENTS.md), [`skills/fastmcp-bdi/SKILL.md`](./skills/fastmcp-bdi/SKILL.md), [`llms.txt`](./llms.txt), and [`llms-full.txt`](./llms-full.txt). Paste the Markdown block below into any AI coding agent (Antigravity, Claude Code, Cursor, Copilot, Codex) to install, implement, and document with `FastMCP-BDI`:

````markdown
# AI Agent Instructions — FastMCP-BDI v0.2.0 (`mcp-bdi/1.0`)
Context: https://nexNation.github.io/FastMCP-BDI/llms-full.txt | Repo rules: AGENTS.md

1. INSTALLATION:
   - Zero-Infra Default (includes JWE Sealer + 100% Python FileTreeStore):
     `uv add "fastmcp-bdi @ git+https://github.com/nexNation/FastMCP-BDI.git"`
   - Optional Redis cluster extra:
     `uv add "fastmcp-bdi[redis] @ git+https://github.com/nexNation/FastMCP-BDI.git"`
   - Optional Agent Skill: copy `skills/fastmcp-bdi/SKILL.md` to `~/.agents/skills/fastmcp-bdi/SKILL.md`.

2. IMPLEMENTATION:
   - Use `FastMCPBDI(name, peer_id=..., public_uri=...)` for symmetric nodes (never build ad-hoc REST webhooks).
   - Mark reverse callback receivers with `@peer.callback_tool`.
   - Issue consumption-time grants via `await caller.issue_grant(allowed_scopes=[...], ttl_seconds=..., single_use=True, expected_output_schema={...})`.
   - Store grants on the worker (`await worker.register_inbound_grant(grant)`) and invert initiative asynchronously (`await worker.initiate_reverse_call(grant_id, tool_name, payload)`).
   - For multi-peer / NAT-isolated meshes, use `BDIRouter(..., stateless_jwe=True, sealing_secret="...")` + `ACLRoutePolicy` (zero Redis required!) and optionally `KeyValueGrantStore.from_filetree("./.bdi_state")` (or any of FastMCP's 20+ `AsyncKeyValue` stores). Workers call `bdi__router_callback`.
   - For non-FastMCP Starlette/FastAPI/MCP-SDK apps, wrap with `BDIASGIMiddleware`.
   - Test in-memory over real Streamable HTTP with `VirtualBDIMesh` (`fastmcp_bdi.testing`).

3. DOCUMENTATION:
   - Document every peer's `peer_id`, `/.well-known/mcp-bdi.json` discovery URL, `@peer.callback_tool` contracts, `expected_output_schema`, and `ACLRoutePolicy` matrix.
   - When contributing to FastMCP-BDI, keep EN, PT-BR, ES, and DE docs synchronized and validate with `uv run pytest -v && uv run mkdocs build --strict`.
````

---

## 📜 Documentation & License

- **Full Multi-Language Docs (EN / PT / ES / DE):** [https://nexNation.github.io/FastMCP-BDI/](https://nexNation.github.io/FastMCP-BDI/)
- **Open Protocol Specification:** [spec/RFC-0001-BDI-v1.md](./spec/RFC-0001-BDI-v1.md)
- **License:** [Apache 2.0](./LICENSE) — Copyright © 2026 nexNation
