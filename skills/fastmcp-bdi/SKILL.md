---
name: fastmcp-bdi
description: >-
  Install, implement, test, and document symmetric Bidirectional Initiative
  (mcp-bdi/1.0) nodes and multi-peer BDIRouter meshes on top of FastMCP 4.2+.
  Use whenever building async MCP callbacks, reverse session grants with OAuth/JWT
  and TTL, deterministic-to-agent or agent-to-agent MCP buses, or extending
  FastMCP-BDI documentation.
metadata:
  author: nexNation
  version: "0.2.0"
  license: Apache-2.0
---

# FastMCP-BDI Skill (`mcp-bdi/1.0`)

Use this skill whenever a task involves **asynchronous callbacks over MCP**, **symmetric session initiative**, **Agent-to-Agent (A2A) + MCP unification**, **deterministic systems (Omnichannel, ERP, batch workers) calling or receiving async callbacks via MCP**, or **multi-peer routing (`BDIRouter`)**.

---

## 1. Installation

```bash
# Standard installation with uv
uv add "fastmcp-bdi @ git+https://github.com/nexNation/FastMCP-BDI.git"

# Distributed production setup with Redis TTL store
uv add "fastmcp-bdi[redis] @ git+https://github.com/nexNation/FastMCP-BDI.git"
```

---

## 2. Core Implementation Recipes

### Recipe A: Peer-to-Peer Reverse Session Initiative

```python
import asyncio
from typing import Any
from fastmcp_bdi import FastMCPBDI

# 1. Caller node (can be an AI agent OR a 100% deterministic gateway)
caller = FastMCPBDI(
    "Caller-Service",
    peer_id="caller-01",
    public_uri="https://caller.internal/mcp",
)

@caller.callback_tool
async def on_job_completed(job_id: str, output_url: str) -> dict[str, str]:
    """Authorized reverse-initiative callback tool."""
    return {"status": "acknowledged", "job_id": job_id}

# 2. Worker node
worker = FastMCPBDI(
    "Async-Worker",
    peer_id="worker-01",
    public_uri="https://worker.internal/mcp",
)

@worker.tool
async def submit_job(job_id: str, grant: dict[str, Any]) -> dict[str, str]:
    registered = await worker.register_inbound_grant(grant)

    async def _process() -> None:
        await asyncio.sleep(0.5)
        await worker.initiate_reverse_call(
            grant_id=registered.grant_id,
            target_tool="on_job_completed",
            arguments={"job_id": job_id, "output_url": f"https://cdn.internal/{job_id}.pdf"},
        )

    asyncio.create_task(_process())
    return {"status": "queued", "grant_id": registered.grant_id}

# 3. Caller issues a strict, single-use grant at consumption time:
async def trigger() -> InitiativeGrant:
    return await caller.issue_grant(
        allowed_scopes=["on_job_completed"],
        subject_peer_id="worker-01",
        ttl_seconds=900,
        single_use=True,
        expected_output_schema={
            "type": "object",
            "required": ["job_id", "output_url"],
            "properties": {
                "job_id": {"type": "string"},
                "output_url": {"type": "string", "pattern": "^https://"},
            },
        },
    )
```

### Recipe B: Zero-Redis Stateless JWE `BDIRouter` & `KeyValueGrantStore`

Use `BDIRouter` to decouple fast callers (Voice/Chat) from slow or NAT-isolated workers (AutoCAD/Batch) under centralized `ACLRoutePolicy`. Since `v0.2.0`, `BDIRouter` defaults to `stateless_jwe=True` (RFC 7516 `A256GCM` via `RouteSealer`), encrypting the caller route inside the Proxy Grant JWT so **no Redis server is required**, and supports `KeyValueGrantStore` (`FileTreeStore` 100% pure Python + 20+ `AsyncKeyValue` cloud stores), `SQLiteGrantStore`, and `BDIASGIMiddleware`:

```python
from fastmcp_bdi import ACLRoutePolicy, BDIRouter, KeyValueGrantStore

router = BDIRouter(
    "Studio-Router",
    peer_id="studio-router",
    public_uri="https://router.internal/mcp",
    stateless_jwe=True,
    sealing_secret="cluster-wide-32-byte-jwe-sealing-secret",
    store=KeyValueGrantStore.from_filetree("./.bdi_state"),
    policy=ACLRoutePolicy({
        "voice-agent": {"autocad-agent": {"generate_floorplan"}},
    }),
)

# Register peers dynamically:
# await router.register_peer(peer_id="voice-agent", mcp_endpoint="http://voice:8000/mcp")
# await router.register_peer(peer_id="autocad-agent", mcp_endpoint="http://autocad:8000/mcp")

# Delegate non-blocking (returns task_id in ~1ms, injects proxy `grant_id` into target tool):
# receipt = await router.delegate(
#     caller_peer_id="voice-agent",
#     target_peer_id="autocad-agent",
#     target_tool="generate_floorplan",
#     caller_grant=caller_grant,
#     arguments={"call_id": "CALL-1", "rooms": 3},
#     async_dispatch=True,
# )

# Worker sends intermediate or final callbacks back to Router via `bdi__router_callback`:
# await autocad_agent.initiate_reverse_call(
#     grant_id=grant_id,
#     target_tool="bdi__router_callback",
#     arguments={"callback_tool": "deliver_floorplan", "payload": {...}},
# )
```

### Recipe C: Zero-Port Testing (`VirtualBDIMesh`)

Always test multi-peer BDI flows with `VirtualBDIMesh` (real Starlette ASGI + Streamable HTTP + JWT headers in memory, zero TCP ports):

```python
from fastmcp_bdi.testing import VirtualBDIMesh

async with VirtualBDIMesh(router, caller, worker) as mesh:
    ...
```

---

## 3. Security & Protocol Checklist

- Always scope `allowed_scopes` to exact `@peer.callback_tool` names (never `"*"` in production).
- Keep `max_depth=0` unless multi-hop sub-delegation is required; use `await peer.subdelegate_grant(...)` when `max_depth > 0`.
- Standard discovery routes are automatic on `peer.http_app(path="/mcp")`:
  - `GET /.well-known/mcp-bdi.json` (`PeerCard`)
  - `GET /.well-known/jwks.json` (RFC 7517 public keys)
- Standard JSON-RPC error codes: `-32001` (`BDI_INVALID_TOKEN`), `-32002` (`BDI_GRANT_EXPIRED`), `-32003` (`BDI_SCOPE_FORBIDDEN`), `-32004` (`BDI_GRANT_REVOKED`), `-32005` (`BDI_GRANT_NOT_FOUND`), `-32006` (`BDI_DEPTH_EXCEEDED`), `-32007` (`BDI_CONTRACT_VIOLATION`), `-32008` (`BDI_ROUTE_FORBIDDEN`), `-32009` (`BDI_PEER_NOT_FOUND`).
