# Início Rápido

Coloque dois nós trocando concessões reversas e invertendo a iniciativa em menos de 2 minutos.

---

## 1. Instalação

```bash
git clone https://github.com/nexNation/FastMCP-BDI.git
cd FastMCP-BDI
uv sync --all-extras
```

Ou adicione diretamente a um projeto `uv` existente:

```bash
uv add "git+https://github.com/nexNation/FastMCP-BDI.git"
```

---

## 2. Seus Primeiros Nós com Iniciativa Bidirecional

Toda instância de `FastMCPBDI` herda de `fastmcp.FastMCP` (4.2+), mantendo `@node.tool`, `@node.resource` e `@node.prompt` 100% compatíveis. Ferramentas criadas para receber chamadas reversas utilizam `@node.callback_tool`.

```python
import asyncio
from fastmcp_bdi import FastMCPBDI
from fastmcp_bdi.testing import VirtualBDIMesh

async def main() -> None:
    # Nó A: Gateway Determinístico de Chat Omnichannel
    omni = FastMCPBDI(
        "Omnichannel-Gateway",
        peer_id="omni-core",
        public_uri="http://omni.local/mcp",
    )

    @omni.tool
    async def internal_transfer_queue(ticket_id: str) -> str:
        """Ferramenta interna — automaticamente invisível para chamadores com Grant BDI!"""
        return f"transferred:{ticket_id}"

    @omni.callback_tool
    async def on_invoice_ready(ticket_id: str, invoice_url: str, amount: float) -> dict[str, str]:
        print(f"[Omnichannel] Boleto pronto para {ticket_id}: {invoice_url} (R$ {amount})")
        return {"status": "sent_to_customer"}

    # Nó B: Worker Assíncrono de Faturamento
    billing = FastMCPBDI(
        "Billing-Worker",
        peer_id="billing-worker-01",
        public_uri="http://billing.local/mcp",
    )

    async with VirtualBDIMesh(omni, billing):
        # 1. Nó A emite grant reverso de uso único com contrato JSON Schema estrito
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

        # 2. Nó B registra o grant recebido no ato do consumo
        await billing.register_inbound_grant(grant)

        # 3. Mais tarde, o Nó B assume a iniciativa e chama o Nó A via Streamable HTTP!
        result = await billing.initiate_reverse_call(
            grant_id=grant.grant_id,
            target_tool="on_invoice_ready",
            arguments={
                "ticket_id": "TKT-9042",
                "invoice_url": "https://cdn.billing.local/TKT-9042.pdf",
                "amount": 1490.50,
            },
        )
        print("[Billing] Resposta do callback:", result)

asyncio.run(main())
```

---

## 3. Subindo em Produção com Uvicorn / Starlette (Zero-Redis por Padrão na `v0.2.0`)

Como `FastMCPBDI` e `BDIRouter` herdam `FastMCP.http_app()`, publicar em produção usa ASGI padrão — **sem precisar subir servidor Redis**:

- Use **`KeyValueGrantStore.from_filetree("./.bdi_state")`** para **persistência em disco 100% Python puro** com TTL nativo (ou qualquer um dos 20+ backends `AsyncKeyValue` do FastMCP 4.2, como Firestore, DynamoDB, PostgreSQL, S3, Valkey, ou `RedisGrantStore`).
- No `BDIRouter`, `stateless_jwe=True` (padrão) sela a rota dentro do próprio JWT do Proxy Grant usando **RFC 7516 JWE (`A256GCM`)**, sobrevivendo a *restarts* e réplicas *serverless* em memória!

```python
import uvicorn
from fastmcp_bdi import BDIRouter, FastMCPBDI, KeyValueGrantStore

# Persistência local 100% Python puro sem daemon (ou RedisGrantStore / SQLiteGrantStore)
store = KeyValueGrantStore.from_filetree("./.bdi_state")

peer = FastMCPBDI(
    "Production-Node",
    peer_id="prod-node-01",
    public_uri="https://node01.internal/mcp",
    store=store,
)

# Ou suba um Roteador 100% Stateless Sealed JWE em múltiplas réplicas serverless:
router = BDIRouter(
    "Serverless-Router",
    peer_id="mesh-router",
    public_uri="https://router.internal/mcp",
    stateless_jwe=True,
    sealing_secret="segredo-cluster-32-bytes-jwe-a256gcm",
    store=store,
)

app = peer.http_app(path="/mcp")

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
```

Endpoints públicos expostos automaticamente:

- `GET http://localhost:8000/.well-known/mcp-bdi.json` → Metadados `PeerCard`
- `GET http://localhost:8000/.well-known/jwks.json` → Chaves públicas `Ed25519` / `RSA` em formato JWKS

---

## 🤖 Blueprint em Markdown para IAs (Instalação e Implementação de Nós)

````markdown
# Tarefa para IA: Instalar e Implementar Nós FastMCPBDI
Contexto: https://nexNation.github.io/FastMCP-BDI/llms-full.txt

1. INSTALAÇÃO:
   - Padrão Zero-Infra (já inclui JWE Sealer + FileTreeStore 100% Python):
     `uv add "fastmcp-bdi @ git+https://github.com/nexNation/FastMCP-BDI.git"`
   - Extra opcional `[redis]` apenas se optar por `RedisGrantStore`.
2. IMPLEMENTAÇÃO:
   - Instancie `FastMCPBDI` (ou `BDIRouter(..., stateless_jwe=True)` para roteamento multi-nó sem Redis).
   - Persista estado localmente com `KeyValueGrantStore.from_filetree("./.bdi_state")` (ou qualquer um dos 20+ stores `AsyncKeyValue` do FastMCP).
   - Exponha alvos de retorno com `@peer.callback_tool` e valide contratos via `expected_output_schema` em `await caller.issue_grant(...)`.
   - Teste em memória com `VirtualBDIMesh` (`from fastmcp_bdi.testing import VirtualBDIMesh`) e execute `uv run pytest -v`.
3. DOCUMENTAÇÃO:
   - Documente comandos de instalação, inicialização ASGI (`peer.http_app(path="/mcp")`) e schemas das callback tools em Markdown.
````
