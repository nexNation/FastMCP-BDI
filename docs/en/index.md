# FastMCP-BDI (`mcp-bdi/1.0` — `v0.2.0`)

**Symmetric Session Initiative, Consumption-Time Return Contracts, and Zero-Redis Stateless Multi-Peer Routing for FastMCP 4.2+.**

!!! success "New in v0.2.0 — Zero-Redis Architecture & Framework Decoupling"
    - **Stateless Sealed JWE Router (`RouteSealer` RFC 7516 `A256GCM`):** `BDIRouter(..., stateless_jwe=True)` seals caller routes inside Proxy Grant JWTs — surviving cold restarts and 50+ serverless replicas **with zero Redis and zero database required**.
    - **`KeyValueGrantStore` (20+ Native Backends):** `KeyValueGrantStore.from_filetree("./.bdi_state")` brings **100% pure-Python disk persistence** with native TTL, plus Firestore, DynamoDB, PostgreSQL, S3, Valkey, Vault, `SQLiteGrantStore`, and `RedisGrantStore`.
    - **Declarative Event Bus & Pure `BDIASGIMiddleware`:** Pub/Sub fan-out (`bdi__subscribe`/`bdi__publish_event`) and framework-independent pure ASGI JSON-RPC enforcement.

---

## The Problem: Message Bidirectionality ≠ Initiative Symmetry

The **Model Context Protocol (MCP)** provides bidirectional JSON-RPC 2.0 messaging *while a connection stays open*, yet session establishment is strictly **one-sided**:

1. Only the **Caller (Client/Host)** can initiate a session (`initialize`).
2. The **Callee (Server)** is passive: once the HTTP request finishes or if a background workflow takes 45 minutes (AutoCAD floorplan generation, banking batch execution, deep web research, or human-in-the-loop approval), the MCP server cannot wake up and open an authenticated MCP session back to its partner.

!!! tip "The FastMCP-BDI Paradigm Shift"
    **FastMCP-BDI** solves **Session Initiative Symmetry** on top of official **FastMCP 4.2+** without inventing a proprietary wire protocol. Every `FastMCPBDI` node acts simultaneously as an MCP Server (enforcing dynamic OAuth/JWT scopes) and an autonomous MCP Client (inverting session initiative whenever a job or event completes).

---

## Standard MCP vs. Legacy Webhooks vs. FastMCP-BDI

| Feature | Standard MCP | Legacy REST Webhooks | **FastMCP-BDI (`mcp-bdi/1.0`)** |
|---|:---:|:---:|:---:|
| Automatic tool & schema discovery (`tools/list`) | ✅ | ❌ | ✅ **(Filtered dynamically by JWT scope)** |
| Autonomous callback after session closes | ❌ | ✅ | ✅ |
| Zero hardcoded callback URLs | ❌ | ❌ *(static config)* | ✅ **(Ephemeral `InitiativeGrant`)** |
| Pre-flight JSON Schema return validation | ❌ | ❌ *(ad-hoc)* | ✅ **(`expected_output_schema`)** |
| Scoped OAuth/JWT with TTL & single-use | ❌ | ❌ *(static HMAC)* | ✅ **(Ed25519 / RS256 / HS256 / JWKS)** |
| Anti-transitivity hop limit (`max_depth`) | ❌ | ❌ | ✅ **(Prevents *Confused Deputy*)** |
| Agnostic Broker with NAT isolation (`BDIRouter`) | ❌ | ❌ | ✅ **(Stateless JWE `A256GCM` — Zero Redis needed!)** |
| Pluggable Persistence (`AsyncKeyValue` / `FileTree` / `Redis`) | ❌ | ❌ | ✅ **(100% Python `FileTree` + 20+ Cloud Stores)** |
| Framework-independent pure ASGI guard | ❌ | ❌ | ✅ **(`BDIASGIMiddleware` + SemVer `<5.0.0`)** |

---

## Symmetric Initiative Flow

```mermaid
sequenceDiagram
    autonumber
    participant A as Peer A (Omnichannel / Voice Agent)
    participant B as Peer B (Billing Worker / AutoCAD)

    Note over A: Issues InitiativeGrant (Ed25519 JWT)<br/>allowed_scopes=["on_job_ready"], TTL=30m
    A->>B: tools/call("enqueue_job", payload + grant)
    B-->>A: Immediate ACK {"status": "queued"} (Session closed!)

    Note over B: Long-running async execution<br/>(seconds, minutes, or hours...)

    Note over B: Validates expected_output_schema<br/>and INVERTS INITIATIVE!
    B->>A: Opens fresh MCP session (Bearer <grant_token>)
    Note over A: BDIScopeGuardMiddleware:<br/>1. Verifies JWT, TTL, aud & revocation<br/>2. Filters tools/list to allowed_scopes<br/>3. Consumes grant if single_use=True
    B->>A: tools/call("on_job_ready", validated_payload)
    A-->>B: {"delivery_status": "ok"}
```

---

## Built for Both AI Agents and 100% Deterministic Systems

Because `FastMCP-BDI` relies strictly on **JSON Schema contracts** and **OAuth/JWT grants**, **an LLM is completely optional**:

- **Deterministic ↔ Deterministic:** An Omnichannel Chat Gateway dispatches a batch invoice job and receives the generated PDF asynchronously without hardcoded webhook endpoints.
- **AI Agent ↔ Deterministic:** A low-latency Voice Telephony Agent triggers an ERP job and gets notified mid-call (or triggers an outbound callback call if the phone call ended within the grant TTL).
- **AI Agent ↔ AI Agent:** Multiple specialized agents collaborate through `BDIRouter` with centralized ACL governance and `correlation_id` audit trails.

---

## 🤖 AI Agent Markdown Blueprint (Overview & Project Bootstrap)

Copy and paste this Markdown block into your AI coding agent to bootstrap `FastMCP-BDI` in any service or agent repository:

````markdown
# AI Task: Bootstrap FastMCP-BDI (`mcp-bdi/1.0`)
Full LLM Reference: https://nexNation.github.io/FastMCP-BDI/llms-full.txt

- Install: `uv add "fastmcp-bdi @ git+https://github.com/nexNation/FastMCP-BDI.git"`
- Replace passive MCP server or legacy webhook Glue with `FastMCPBDI(name, peer_id=..., public_uri=...)`.
- Use `@peer.callback_tool` for async callback receivers, `issue_grant()` at consumption time, and `initiate_reverse_call()` when jobs complete.
- Document peer IDs, `/.well-known/mcp-bdi.json` endpoints, and JSON Schema return contracts in the project README and `AGENTS.md`.
````
