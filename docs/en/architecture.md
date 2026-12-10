# Architecture & Agnostic Router (`BDIRouter`)

`FastMCP-BDI` separates **domain-agnostic protocol routing** from **application business logic**.

---

## The 4 Core Agnostic Primitives

1. **Neutral Identity & Discovery (`PeerCard`):** Every node serves `/.well-known/mcp-bdi.json` declaring technical capabilities (`peer_id`, `mcp_endpoint`, `auth_algorithms`, `jwks_uri`, `callback_tools`).
2. **Reverse Initiative Envelope (`InitiativeGrant`):** Self-contained grant carrying `grant_id`, `correlation_id`, `callback_uri`, `access_token`, `allowed_scopes`, `expires_at`, `max_depth`, `single_use`, and `expected_output_schema`.
3. **Grant Lifecycle Primitives (`bdi__*`):** Built-in protocol tools (`bdi__register_grant`, `bdi__revoke_grant`, `bdi__grant_status`) and inline handshake support (`capabilities.experimental["mcp.bdi"]`).
4. **Scope & Capability Session Broker (`BDIRouter`):** Pure message switch and OAuth/ACL enforcer with zero domain rules embedded.

---

## Hub-and-Spoke Topology with `BDIRouter`

In multi-node environments — such as a **Voice Telephony Agent** (millisecond latency) collaborating with an **AutoCAD Engineering Agent** (multi-minute jobs behind local NAT) and an **Omnichannel System** — point-to-point coupling quickly becomes unmanageable.

`BDIRouter` centralizes governance, backpressure, and network isolation:

```mermaid
flowchart LR
    V["📞 Voice Agent<br/>(Millisecond Latency)"]
    O["💬 Omnichannel Gateway<br/>(Deterministic)"]
    R{{"🛡️ BDIRouter<br/>ACLRoutePolicy + Proxy Grants<br/>Memory / Redis Store"}}
    C["📐 AutoCAD Workstation<br/>(Behind NAT / Heavy CAD)"]
    W["⚙️ Batch Worker<br/>(Async Jobs)"]

    V -- "1. bdi__delegate + Caller Grant" --> R
    O -- "1. bdi__delegate + Caller Grant" --> R
    R -- "2. Proxy Grant (callback_uri = Router)" --> C
    R -- "2. Proxy Grant (callback_uri = Router)" --> W
    C -. "3. bdi__router_callback" .-> R
    W -. "3. bdi__router_callback" .-> R
    R -. "4. Verified relay to Caller" .-> V
    R -. "4. Verified relay to Caller" .-> O
```

### Key Benefits of `BDIRouter`

- **Complete Network & Credential Isolation:** When Node A delegates to Node B via `BDIRouter`, the router stores `proxy_grant_id -> caller_grant` in Redis/Memory and mints a fresh **Proxy Grant** pointing `callback_uri` to the **Router itself**. Node B never learns Node A's internal URL or original token.
- **Pace Translation (Non-Blocking Dispatch):** With `async_dispatch=True` (default), `router.delegate(...)` validates policy, schedules background delivery to the heavy worker, and returns an `accepted` receipt (`task_id`, `route_id`, `correlation_id`) in ~1ms so live phone calls or chat webhooks never stall.
- **Declarative Matrix Governance (`ACLRoutePolicy`):**

```python
from fastmcp_bdi import ACLRoutePolicy, BDIRouter

policy = ACLRoutePolicy({
    "voice-agent": {"autocad-agent": {"generate_floorplan"}},
    "omnichannel": {"billing-worker": {"*"}},
    # Any unlisted route (e.g. web-scraper -> voice-agent) is denied with -32008 BDI_ROUTE_FORBIDDEN!
})

router = BDIRouter(
    "Studio-Router",
    peer_id="studio-router",
    public_uri="https://router.internal/mcp",
    policy=policy,
)
```

---

## Zero-Redis Stateless Sealed JWE Routing (`RouteSealer` — `v0.2.0+`)

By default (`stateless_jwe=True`), `BDIRouter` seals the `MediatedRouteRecord` (`caller_grant`, private callback URL, original token, and `expected_output_schema`) directly inside the Proxy Grant JWT using **RFC 7516 JWE (`alg=dir`, `enc=A256GCM`)**:

- **Zero Redis / Zero Database Required:** Even if `BDIRouter` restarts or scales across 50 serverless replicas (Cloud Run / Lambda / Kubernetes) sharing `sealing_secret`, any replica decrypts the JWE in `< 0.1 ms` in RAM and relays the callback!
- **Full Blind Isolation Preserved:** The worker receives an opaque AES-256-GCM ciphertext (`bdi_jwe`) and never learns the caller's internal endpoint or token.

```python
router = BDIRouter(
    "Serverless-Router",
    peer_id="serverless-router",
    public_uri="https://router.internal/mcp",
    stateless_jwe=True,
    sealing_secret="cluster-wide-32-byte-jwe-sealing-secret",
    policy=policy,
)
```

---

## Pluggable Storage Backends (`GrantStore`)

| Store | Best For | TTL & Concurrency Mechanism |
|---|---|---|
| `RouteSealer` (JWE `A256GCM`) | **Stateless / serverless `BDIRouter` Proxy Grants** (zero DB, zero Redis) | Cryptographic `exp` inside signed & encrypted JWE token |
| `KeyValueGrantStore` (`FileTreeStore` / 20+ stores) | **100% pure-Python disk persistence** (`KeyValueGrantStore.from_filetree()`) or cloud KV (Firestore, DynamoDB, Postgres, S3, Valkey) via FastMCP's built-in `py-key-value-aio` | Native `AsyncKeyValue` TTL expiration |
| `MemoryGrantStore` | Local development, unit tests, single-process services | Async `asyncio.Lock` with automatic lazy TTL purge |
| `SQLiteGrantStore` | Single-host bare-metal services surviving restarts (stdlib `sqlite3`) | SQLite WAL mode + indexed `expires_ts` automatic purge |
| `RedisGrantStore` | High-throughput distributed multi-worker clusters | Native Redis `SET ... EX <ttl>` expiration + atomic `SET NX` single-use lock |

---

## Declarative Event Bus (`bdi__subscribe` / `bdi__publish_event`)

To eliminate point-to-point REST webhooks altogether, `BDIRouter` supports grant-backed event subscriptions with glob topics (`message.*`), multi-tenant isolation (`tenant_id`), payload filters, `expected_output_schema` contract validation, and multi-subscriber fan-out via `bdi__subscribe`, `bdi__unsubscribe`, `bdi__list_subscriptions`, and `bdi__publish_event`.

---

## 🤖 AI Agent Markdown Blueprint (`BDIRouter` & Multi-Node Architecture)

````markdown
# AI Task: Architect & Implement a Zero-Redis Stateless JWE BDIRouter (v0.2.0)
Context: https://nexNation.github.io/FastMCP-BDI/llms-full.txt

1. INSTALLATION:
   `uv add "fastmcp-bdi @ git+https://github.com/nexNation/FastMCP-BDI.git"`
2. IMPLEMENTATION:
   - Instantiate `BDIRouter(name, peer_id=..., public_uri=..., stateless_jwe=True, sealing_secret="...", store=KeyValueGrantStore.from_filetree("./.bdi_state"), policy=ACLRoutePolicy({...}))`.
   - Register each specialist node via `await router.register_peer(peer_id=..., mcp_endpoint=..., capabilities=[...])`.
   - Delegate long tasks with `await router.delegate(..., async_dispatch=True)` and ensure workers call `bdi__router_callback` using their injected `grant_id` (or use `bdi__subscribe`/`bdi__publish_event` for event fan-out).
3. DOCUMENTATION:
   - Include a Mermaid Hub-and-Spoke diagram, the complete `ACLRoutePolicy` matrix, and `correlation_id` audit fields in your architecture Markdown docs.
````
