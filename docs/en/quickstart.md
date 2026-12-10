# Quickstart

Get two peers exchanging reverse session grants and inverting initiative in under 2 minutes.

---

## 1. Installation

```bash
git clone https://github.com/nexNation/FastMCP-BDI.git
cd FastMCP-BDI
uv sync --all-extras
```

Or add `fastmcp-bdi` directly to an existing `uv` project:

```bash
uv add "git+https://github.com/nexNation/FastMCP-BDI.git"
```

---

## 2. Your First Bidirectional Initiative Nodes

Every `FastMCPBDI` instance subclasses official `fastmcp.FastMCP` (4.2+), so standard `@node.tool`, `@node.resource`, and `@node.prompt` decorators work unchanged. Tools meant to receive reverse callbacks use `@node.callback_tool`.

```python
import asyncio
from fastmcp_bdi import FastMCPBDI
from fastmcp_bdi.testing import VirtualBDIMesh

async def main() -> None:
    # Peer A: Deterministic Omnichannel Gateway
    omni = FastMCPBDI(
        "Omnichannel-Gateway",
        peer_id="omni-core",
        public_uri="http://omni.local/mcp",
    )

    @omni.tool
    async def internal_transfer_queue(ticket_id: str) -> str:
        """Internal tool — automatically hidden from BDI Grant callers!"""
        return f"transferred:{ticket_id}"

    @omni.callback_tool
    async def on_invoice_ready(ticket_id: str, invoice_url: str, amount: float) -> dict[str, str]:
        print(f"[Omnichannel] Invoice ready for {ticket_id}: {invoice_url} (${amount})")
        return {"status": "sent_to_customer"}

    # Peer B: Background Billing Worker
    billing = FastMCPBDI(
        "Billing-Worker",
        peer_id="billing-worker-01",
        public_uri="http://billing.local/mcp",
    )

    async with VirtualBDIMesh(omni, billing):
        # 1. Peer A mints a single-use reverse grant with a strict JSON Schema contract
        grant = await omni.issue_grant(
            allowed_scopes=["on_invoice_ready"],
            subject_peer_id="billing-worker-01",
            ttl_seconds=900,
            single_use=True,
            expected_output_schema={
                "type": "object",
                "required": ["ticket_id", "invoice_url", "amount"],
                "properties": {
                    "ticket_id": {"type": "string"},
                    "invoice_url": {"type": "string", "pattern": "^https://"},
                    "amount": {"type": "number", "minimum": 0.01},
                },
            },
        )

        # 2. Peer B registers the grant received during task consumption
        await billing.register_inbound_grant(grant)

        # 3. Later, Peer B assumes initiative and calls back Peer A over Streamable HTTP!
        result = await billing.initiate_reverse_call(
            grant_id=grant.grant_id,
            target_tool="on_invoice_ready",
            arguments={
                "ticket_id": "TKT-9042",
                "invoice_url": "https://cdn.billing.local/TKT-9042.pdf",
                "amount": 1490.50,
            },
        )
        print("[Billing] Callback result:", result)

asyncio.run(main())
```

---

## 3. Running in Production with Uvicorn / Starlette (Zero-Redis by Default in `v0.2.0`)

Because `FastMCPBDI` and `BDIRouter` inherit `FastMCP.http_app()`, deploying to production uses standard ASGI — **with zero external Redis daemon required**:

- Use **`KeyValueGrantStore.from_filetree("./.bdi_state")`** for **100% pure-Python disk persistence** with native TTL (or plug any of FastMCP's 20+ `AsyncKeyValue` stores such as Firestore, DynamoDB, PostgreSQL, S3, Valkey, or `RedisGrantStore`).
- On `BDIRouter`, `stateless_jwe=True` (default) seals `MediatedRouteRecord` inside the Proxy Grant JWT using **RFC 7516 JWE (`A256GCM`)**, surviving restarts and serverless multi-replica scaling in RAM!

```python
import uvicorn
from fastmcp_bdi import BDIRouter, FastMCPBDI, KeyValueGrantStore

# 100% pure-Python zero-daemon persistent store (or RedisGrantStore / SQLiteGrantStore)
store = KeyValueGrantStore.from_filetree("./.bdi_state")

peer = FastMCPBDI(
    "Production-Node",
    peer_id="prod-node-01",
    public_uri="https://node01.internal/mcp",
    store=store,
)

# Or run a 100% Stateless Sealed JWE Router across serverless replicas:
router = BDIRouter(
    "Serverless-Router",
    peer_id="mesh-router",
    public_uri="https://router.internal/mcp",
    stateless_jwe=True,
    sealing_secret="cluster-wide-32-byte-jwe-sealing-secret",
    store=store,
)

app = peer.http_app(path="/mcp")

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
```

Verify public discovery endpoints right away:

- `GET http://localhost:8000/.well-known/mcp-bdi.json` → `PeerCard` discovery metadata
- `GET http://localhost:8000/.well-known/jwks.json` → Public `Ed25519` / `RSA` JWKS keys

---

## 4. Zero-Port Integration Testing (`VirtualBDIMesh`)

`fastmcp_bdi.testing.VirtualBDIMesh` routes real Starlette ASGI lifespans and Streamable HTTP headers in memory by hostname (`http://omni.local/mcp`, `http://router.local/mcp`), letting your `pytest` suites test multi-node reverse flows in milliseconds without opening TCP sockets.

---

## 🤖 AI Agent Markdown Blueprint (Installation & Peer Implementation)

````markdown
# AI Task: Install & Implement FastMCPBDI Peers
Context: https://nexNation.github.io/FastMCP-BDI/llms-full.txt

1. INSTALLATION:
   - Zero-Infra Default (includes JWE Sealer + 100% Python FileTreeStore):
     `uv add "fastmcp-bdi @ git+https://github.com/nexNation/FastMCP-BDI.git"`
   - Optional `[redis]` extra only when using `RedisGrantStore`.
2. IMPLEMENTATION:
   - Subclass/instantiate `FastMCPBDI` (or `BDIRouter(..., stateless_jwe=True)` for zero-Redis multi-node routing).
   - Persist state locally with `KeyValueGrantStore.from_filetree("./.bdi_state")` (or any of FastMCP's 20+ `AsyncKeyValue` cloud backends).
   - Expose callback targets with `@peer.callback_tool` and validate return payloads via `expected_output_schema` in `await caller.issue_grant(...)`.
   - Test with `VirtualBDIMesh` (`from fastmcp_bdi.testing import VirtualBDIMesh`) and run `uv run pytest -v`.
3. DOCUMENTATION:
   - Document installation steps, ASGI startup (`peer.http_app(path="/mcp")`), and callback tool schemas in Markdown for both humans and AI agents.
````
