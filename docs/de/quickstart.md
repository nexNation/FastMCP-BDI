# Schnellstart

Starten Sie in weniger als 2 Minuten zwei Knoten, die Reverse-Grants austauschen und die Sitzungsinitiative umkehren.

---

## 1. Installation

```bash
git clone https://github.com/nexNation/FastMCP-BDI.git
cd FastMCP-BDI
uv sync --all-extras
```

Oder direkt in ein bestehendes `uv`-Projekt einbinden:

```bash
uv add "git+https://github.com/nexNation/FastMCP-BDI.git"
```

---

## 2. Ihre Ersten Knoten mit Bidirektionaler Initiative

Jede `FastMCPBDI`-Instanz erbt von `fastmcp.FastMCP` (4.2+), sodass `@node.tool`, `@node.resource` und `@node.prompt` unverändert funktionieren. Callback-Zielwerkzeuge werden mit `@node.callback_tool` markiert.

```python
import asyncio
from fastmcp_bdi import FastMCPBDI
from fastmcp_bdi.testing import VirtualBDIMesh

async def main() -> None:
    omni = FastMCPBDI(
        "Omnichannel-Gateway",
        peer_id="omni-core",
        public_uri="http://omni.local/mcp",
    )

    @omni.tool
    async def internal_transfer_queue(ticket_id: str) -> str:
        """Internes Tool — für BDI-Grant-Aufrufer automatisch unsichtbar!"""
        return f"transferred:{ticket_id}"

    @omni.callback_tool
    async def on_invoice_ready(ticket_id: str, invoice_url: str, amount: float) -> dict[str, str]:
        print(f"[Omnichannel] Rechnung bereit für {ticket_id}: {invoice_url} ({amount} €)")
        return {"status": "sent_to_customer"}

    billing = FastMCPBDI(
        "Billing-Worker",
        peer_id="billing-worker-01",
        public_uri="http://billing.local/mcp",
    )

    async with VirtualBDIMesh(omni, billing):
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

        await billing.register_inbound_grant(grant)

        # Später übernimmt Knoten B die Initiative und ruft Knoten A per Streamable HTTP auf:
        result = await billing.initiate_reverse_call(
            grant_id=grant.grant_id,
            target_tool="on_invoice_ready",
            arguments={
                "ticket_id": "TKT-9042",
                "invoice_url": "https://cdn.billing.local/TKT-9042.pdf",
                "amount": 1490.50,
            },
        )
        print("[Billing] Rückgabe:", result)

asyncio.run(main())
```

---

## 3. Produktivbetrieb mit Uvicorn / Starlette

```python
import uvicorn
from fastmcp_bdi import FastMCPBDI, RedisGrantStore

store = RedisGrantStore.from_url("redis://localhost:6379/0")

peer = FastMCPBDI(
    "Production-Node",
    peer_id="prod-node-01",
    public_uri="https://node01.internal/mcp",
    store=store,
)

app = peer.http_app(path="/mcp")

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
```

Automatisch bereitgestellte Discovery-Endpunkte:

- `GET http://localhost:8000/.well-known/mcp-bdi.json` → `PeerCard`-Metadaten
- `GET http://localhost:8000/.well-known/jwks.json` → Öffentliche `Ed25519`- / `RSA`-JWKS-Schlüssel

---

## 🤖 Markdown-Blueprint für KI-Agenten (Installation & Knoten-Implementierung)

````markdown
# KI-Aufgabe: FastMCPBDI-Knoten installieren & implementieren
Kontext: https://nexNation.github.io/FastMCP-BDI/llms-full.txt

1. INSTALLATION:
   - `uv add "fastmcp-bdi @ git+https://github.com/nexNation/FastMCP-BDI.git"`
   - Bei verteilten Multi-Worker-Deployments das Extra `[redis]` ergänzen.
2. IMPLEMENTIERUNG:
   - `FastMCPBDI` instanziieren (kompatibel mit FastMCP 4.2+).
   - Callback-Tools mit `@peer.callback_tool` markieren und Rückgaben per `expected_output_schema` in `await caller.issue_grant(...)` absichern.
   - Mit `VirtualBDIMesh` (`from fastmcp_bdi.testing import VirtualBDIMesh`) testen und `uv run pytest -v` ausführen.
3. DOKUMENTATION:
   - Installationsbefehle, ASGI-Start (`peer.http_app(path="/mcp")`) und Callback-Schemas in Markdown dokumentieren.
````
