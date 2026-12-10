# Inicio Rápido

Pon a dos nodos intercambiando concesiones inversas e invirtiendo la iniciativa en menos de 2 minutos.

---

## 1. Instalación

```bash
git clone https://github.com/nexNation/FastMCP-BDI.git
cd FastMCP-BDI
uv sync --all-extras
```

O añádelo directamente a tu proyecto `uv`:

```bash
uv add "git+https://github.com/nexNation/FastMCP-BDI.git"
```

---

## 2. Tus Primeros Nodos con Iniciativa Bidireccional

Cada instancia de `FastMCPBDI` hereda de `fastmcp.FastMCP` (4.2+), por lo que `@node.tool`, `@node.resource` y `@node.prompt` funcionan sin cambios. Las herramientas destinadas a recibir llamadas inversas usan `@node.callback_tool`.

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
        """Herramienta interna — ¡oculta automáticamente para tokens BDI!"""
        return f"transferred:{ticket_id}"

    @omni.callback_tool
    async def on_invoice_ready(ticket_id: str, invoice_url: str, amount: float) -> dict[str, str]:
        print(f"[Omnicanal] Factura lista para {ticket_id}: {invoice_url} (${amount})")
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

        # Más tarde, el Nodo B asume la iniciativa y llama al Nodo A vía Streamable HTTP:
        result = await billing.initiate_reverse_call(
            grant_id=grant.grant_id,
            target_tool="on_invoice_ready",
            arguments={
                "ticket_id": "TKT-9042",
                "invoice_url": "https://cdn.billing.local/TKT-9042.pdf",
                "amount": 1490.50,
            },
        )
        print("[Billing] Respuesta:", result)

asyncio.run(main())
```

---

## 3. Despliegue en Producción con Uvicorn / Starlette (Cero-Redis por Defecto en `v0.2.0`)

Con `KeyValueGrantStore.from_filetree("./.bdi_state")` obtienes **persistencia en disco 100% Python puro** con TTL nativo, y con `BDIRouter(..., stateless_jwe=True)` las rutas viajan cifradas en **RFC 7516 JWE (`A256GCM`)** sin necesitar servidor Redis:

```python
import uvicorn
from fastmcp_bdi import BDIRouter, FastMCPBDI, KeyValueGrantStore

store = KeyValueGrantStore.from_filetree("./.bdi_state")

peer = FastMCPBDI(
    "Production-Node",
    peer_id="prod-node-01",
    public_uri="https://node01.internal/mcp",
    store=store,
)

router = BDIRouter(
    "Serverless-Router",
    peer_id="mesh-router",
    public_uri="https://router.internal/mcp",
    stateless_jwe=True,
    sealing_secret="secreto-cluster-32-bytes-jwe-a256gcm",
    store=store,
)

app = peer.http_app(path="/mcp")

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
```

Endpoints públicos servidos automáticamente:

- `GET http://localhost:8000/.well-known/mcp-bdi.json` → Metadatos `PeerCard`
- `GET http://localhost:8000/.well-known/jwks.json` → Claves públicas `Ed25519` / `RSA` JWKS

---

## 🤖 Plantilla Markdown para IAs (Instalación e Implementación de Nodos)

````markdown
# Tarea para IA: Instalar e Implementar Nodos FastMCPBDI
Contexto: https://nexNation.github.io/FastMCP-BDI/llms-full.txt

1. INSTALACIÓN:
   - Estándar Cero-Infra (incluye JWE Sealer + FileTreeStore 100% Python):
     `uv add "fastmcp-bdi @ git+https://github.com/nexNation/FastMCP-BDI.git"`
   - Añade `[redis]` opcionalmente si usas `RedisGrantStore`.
2. IMPLEMENTACIÓN:
   - Instancia `FastMCPBDI` o `BDIRouter(..., stateless_jwe=True)` con `KeyValueGrantStore.from_filetree("./.bdi_state")`.
   - Registra herramientas de retorno con `@peer.callback_tool` y valida contratos mediante `expected_output_schema` en `await caller.issue_grant(...)`.
   - Prueba en memoria con `VirtualBDIMesh` (`from fastmcp_bdi.testing import VirtualBDIMesh`) y ejecuta `uv run pytest -v`.
3. DOCUMENTACIÓN:
   - Documenta los pasos de instalación, el arranque ASGI (`peer.http_app(path="/mcp")`) y los esquemas de herramientas callback en Markdown.
````
