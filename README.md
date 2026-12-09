<div align="center">

# ⚡ FastMCP-BDI

### **Bidirectional Initiative Protocol (`mcp-bdi/1.0`) for FastMCP 4.2+**

*O elo perdido entre o **Model Context Protocol (MCP)** e a autonomia **Agent-to-Agent (A2A)** — transformando servidores MCP passivos em nós simétricos capazes de assumir a iniciativa, com contratos de retorno assinados no consumo, escopos OAuth/JWT zero-trust e roteamento multi-nó agnóstico.*

[![Protocol](https://img.shields.io/badge/protocol-mcp--bdi%2F1.0-7C3AED?style=for-the-badge)](./spec/RFC-0001-BDI-v1.md)
[![FastMCP](https://img.shields.io/badge/FastMCP-4.2%2B-0EA5E9?style=for-the-badge)](https://github.com/PrefectHQ/fastmcp)
[![Python](https://img.shields.io/badge/Python-3.11%2B-2563EB?style=for-the-badge&logo=python&logoColor=white)](./pyproject.toml)
[![Security](https://img.shields.io/badge/Zero--Trust-OAuth%20%2F%20Ed25519%20JWT-10B981?style=for-the-badge)](#segurança-zero-trust-anti-confused-deputy)
[![License](https://img.shields.io/badge/License-Apache_2.0-F59E0B?style=for-the-badge)](./LICENSE)

</div>

---

## 🚀 Por que o FastMCP-BDI existe?

O **MCP tradicional** já possui *mensagens* bidirecionais (JSON-RPC 2.0), mas sofre de uma limitação arquitetural fundamental: **a iniciativa é assimétrica**.

> No MCP puro, o servidor nunca "acorda" sozinho para iniciar uma conversa com quem o chamou. Se a conexão HTTP cair ou se uma tarefa demorar 40 minutos (renderizar uma planta no AutoCAD, emitir um lote bancário, concluir uma pesquisa web profunda ou aguardar aprovação humana), o lado chamado fica mudo sem um protocolo externo de webhooks improvisados.

O **FastMCP-BDI** resolve a **Iniciativa Bidirecional** sem criar um protocolo proprietário incompatível e sem precisar alterar uma única linha do núcleo do FastMCP:

1. **Entrega do Contrato no Consumo (`InitiativeGrant`):** Ao acionar um serviço ou agente, quem consome já entrega no payload uma **Concessão de Iniciativa Reversa** contendo endpoint de retorno, token JWT assinado com TTL, escopo exato de tools permitidas e o `expected_output_schema` exigido na resposta.
2. **Desacoplamento Total de Tempo e Conexão:** O nó chamado devolve o ACK em milissegundos e libera a conexão. Segundos ou horas depois, **os papéis se invertem**: o nó chamado instancia um cliente MCP autenticado, abre uma nova sessão contra o chamador (ou Roteador) e executa o contrato de retorno.
3. **100% Agnóstico a IA (Híbrido Determinístico + Agêntico):** Um sistema sem nenhuma IA (como um **Chat Omnichannel**, **ERP** ou **Worker de Faturamento**) fala exatamente a mesma língua contratual que um **Agente de Voz em Telefonia** ou um **Agente Especialista de Engenharia**. Zero URLs chumbadas no código, zero arquiteturas duplicadas de webhooks vs. MCP.
4. **Retrocompatibilidade Total (Graceful Degradation):** Qualquer cliente MCP padrão (Claude Desktop, Cursor, IDEs, SDK oficial) conecta normalmente a um nó `FastMCPBDI` sem quebrar nada.

---

## 📊 MCP Padrão vs. Webhooks Tradicionais vs. FastMCP-BDI

| Capacidade | MCP Padrão | Webhooks REST Tradicionais | **FastMCP-BDI (`mcp-bdi/1.0`)** |
|---|:---:|:---:|:---:|
| Descoberta automática de schemas (`tools/list`) | ✅ | ❌ | ✅ **(Filtrada dinamicamente por token!)** |
| Iniciativa autônoma após fechamento da sessão | ❌ | ✅ | ✅ |
| Zero hardcoding de URLs (endereço entregue no consumo) | ❌ | ❌ *(exige cadastro prévio)* | ✅ **(`InitiativeGrant` efêmero)** |
| Contrato de retorno validado por JSON Schema | ❌ | ❌ *(manual)* | ✅ **(`expected_output_schema`)** |
| Escopo OAuth/JWT por tarefa com TTL e uso único | ❌ | ❌ *(segredo estático)* | ✅ **(Ed25519 / RS256 / HS256 / JWKS)** |
| Controle anti-transitividade (`max_depth`) | ❌ | ❌ | ✅ **(Proteção *Confused Deputy*)** |
| Roteador central com isolamento NAT (`BDIRouter`) | ❌ | ❌ | ✅ **(Proxy Grants + Redis TTL)** |

---

## 🏗️ Como a Arquitetura Funciona

### 1. Fluxo Ponto-a-Ponto (Inversão Simétrica de Iniciativa)

```mermaid
sequenceDiagram
    autonumber
    participant A as Nó A (Omnichannel / Agente Voz)
    participant B as Nó B (Worker Faturamento / AutoCAD)

    Note over A: Emite InitiativeGrant (JWT Ed25519)<br/>allowed_scopes=["on_job_ready"], TTL=30m
    A->>B: tools/call("enqueue_job", payload + grant)
    B-->>A: ACK imediato {"status": "queued"} (Conexão encerrada!)

    Note over B: Processamento pesado assíncrono<br/>(segundos, minutos ou horas...)

    Note over B: Valida expected_output_schema localmente<br/>e INVERTE A INICIATIVA!
    B->>A: Abre nova sessão MCP (Bearer <grant_token>)
    Note over A: BDIScopeGuardMiddleware:<br/>1. Valida JWT, TTL, aud e revogação<br/>2. Oculta tools internas em tools/list<br/>3. Consome grant (se single_use=True)
    B->>A: tools/call("on_job_ready", resultado_validado)
    A-->>B: {"delivery_status": "ok"}
```

### 2. Topologia Hub-and-Spoke com `BDIRouter` (Estúdio Multi-Agente & Sistemas Híbridos)

Em ambientes com perfis de latência opostos — por exemplo, um **Agente de Voz** que responde em milissegundos na linha telefônica e um **Agente AutoCAD** rodando atrás de NAT por vários minutos — o **`BDIRouter`** atua como *Session Broker* zero-trust:

```mermaid
flowchart LR
    V["📞 Agente de Voz<br/>(Baixa Latência)"]
    O["💬 Chat Omnichannel<br/>(100% Determinístico)"]
    R{{"🛡️ BDIRouter<br/>ACL Policy + Proxy Grants<br/>Memory / Redis TTL"}}
    C["📐 Agente AutoCAD<br/>(Atrás de NAT / Tarefa Longa)"]
    W["⚙️ Billing Worker<br/>(Processamento em Lote)"]

    V -- "1. bdi__delegate + Grant" --> R
    O -- "1. bdi__delegate + Grant" --> R
    R -- "2. Proxy Grant (aponta só p/ Router)" --> C
    R -- "2. Proxy Grant (aponta só p/ Router)" --> W
    C -. "3. Iniciativa Reversa (bdi__router_callback)" .-> R
    W -. "3. Iniciativa Reversa (bdi__router_callback)" .-> R
    R -. "4. Relay validado p/ callback original" .-> V
    R -. "4. Relay validado p/ callback original" .-> O
```

- **Isolamento de Rede e Credenciais:** O worker chamado **nunca descobre** o IP/URL interna nem o token original de quem pediu a tarefa — ele recebe apenas um *Proxy Grant* restrito ao Roteador.
- **Governança Centralizada (`ACLRoutePolicy`):** Matriz declarativa de quem pode acionar quem (ex.: `voice-agent` pode acionar `autocad-agent`, mas um scraper externo jamais pode acionar o `voice-agent` para discar ligações).
- **Auditoria Completa:** Toda árvore assíncrona de chamadas e retornos compartilha um único `correlation_id`.

---

## ⚡ Quick Start

### Instalação

```bash
git clone https://github.com/marcio-rgb/FastMCP-BDI.git
cd FastMCP-BDI
uv sync --all-extras
```

### Exemplo 1: Sistema 100% Determinístico (Sem IA) com Contrato de Retorno

```python
import asyncio
from fastmcp_bdi import FastMCPBDI
from fastmcp_bdi.testing import VirtualBDIMesh

async def demo():
    # Nó A: Sistema determinístico de Omnichannel
    omni = FastMCPBDI("Omnichannel", peer_id="omni-core", public_uri="http://omni.local/mcp")

    @omni.tool
    async def internal_admin_reset() -> str:
        """Ferramenta interna: ficará 100% INVISÍVEL para tokens de Grant BDI!"""
        return "reset"

    @omni.callback_tool
    async def on_invoice_ready(ticket_id: str, pdf_url: str) -> dict[str, str]:
        print(f"✅ Boleto entregue no ticket {ticket_id}: {pdf_url}")
        return {"status": "delivered_to_customer"}

    # Nó B: Worker de faturamento
    worker = FastMCPBDI("BillingWorker", peer_id="billing-01", public_uri="http://billing.local/mcp")

    async with VirtualBDIMesh(omni, worker):
        # 1. Omnichannel emite concessão reversa de uso único com contrato JSON Schema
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

        # 2. Worker registra o grant recebido no consumo
        await worker.register_inbound_grant(grant)

        # 3. Quando o job termina, o Worker ASSUME A INICIATIVA e chama o Omnichannel!
        ack = await worker.initiate_reverse_call(
            grant_id=grant.grant_id,
            target_tool="on_invoice_ready",
            arguments={"ticket_id": "TKT-9042", "pdf_url": "https://cdn.local/9042.pdf"},
        )
        print("Resposta do Omnichannel:", ack)

asyncio.run(demo())
```

### Exemplo 2: Roteador Multi-Agente com Redis + Política ACL (`BDIRouter`)

```python
from fastmcp_bdi import ACLRoutePolicy, BDIRouter, RedisGrantStore

store = RedisGrantStore.from_url("redis://localhost:6379/0")

policy = ACLRoutePolicy({
    "voice-agent": {"autocad-agent": {"generate_floorplan"}},
    "omnichannel": {"billing-worker": {"enqueue_invoice_job"}},
})

router = BDIRouter(
    "Studio-Mesh-Router",
    peer_id="studio-router",
    public_uri="https://router.studio.internal/mcp",
    store=store,
    policy=policy,
)

# Exponha como qualquer app ASGI / Starlette / Uvicorn do FastMCP 4.2:
app = router.http_app(path="/mcp")
```

---

## 🛡️ Segurança Zero-Trust (Anti-*Confused Deputy*)

Todo nó `FastMCPBDI` embarca automaticamente o **`BDIScopeGuardMiddleware`** e endpoints abertos de descoberta:

- **Descoberta Padronizada:**
  - `GET /.well-known/mcp-bdi.json` → Publica o `PeerCard` com algoritmos aceitos, `jwks_uri` e lista de `@peer.callback_tool`.
  - `GET /.well-known/jwks.json` → Publica automaticamente as chaves públicas RFC 7517 (`Ed25519` / `RSA`) para validação distribuída sem segredo compartilhado.
- **Princípio do Menor Privilégio em `tools/list`:** Um parceiro autenticado via `InitiativeGrant` enxerga **exclusivamente** as ferramentas listadas em `allowed_scopes`.
- **Consumo Atômico `single_use`:** No Redis (`SET NX EX`) ou em memória, grants de disparo único impedem ataques de *replay* mesmo sob concorrência.
- **Anti-Transitividade (`max_depth`):** Por padrão `max_depth=0` (o nó B pode responder ao nó A, mas é bloqueado se tentar repassar a autorização para um nó C). Quando `max_depth > 0`, `peer.subdelegate_grant(...)` exige redução estrita de escopo (`child_scopes ⊆ parent_scopes`) e teto de expiração (`child_exp ≤ parent_exp`).
- **Revogação Antecipada:** `await caller.revoke_issued_grant(grant_id)` invalida instantaneamente uma concessão antes do vencimento do TTL.

---

## 📂 Estrutura do Projeto

```text
FastMCP-BDI/
├── spec/
│   ├── RFC-0001-BDI-v1.md                       # Especificação formal aberta (agnóstica de linguagem)
│   └── schemas/                                 # JSON Schemas oficiais (Draft 2020-12)
│       ├── initiative-grant.schema.json
│       ├── peer-card.schema.json
│       └── handshake-capability.schema.json
├── src/fastmcp_bdi/
│   ├── peer.py                                  # Classe FastMCPBDI (Servidor + Cliente Reverso)
│   ├── testing.py                               # VirtualBDIMesh (malha Streamable HTTP zero-port)
│   ├── protocol/
│   │   ├── errors.py                            # Erros padronizados JSON-RPC (-32001 a -32009)
│   │   ├── grants.py                            # InitiativeGrant, PeerCard, MediatedRouteRecord
│   │   └── handshake.py                         # Extensão capabilities.experimental["mcp.bdi"]
│   ├── security/
│   │   ├── jwt_manager.py                       # BDITokenManager (EdDSA/RS256/HS256 + JWKS)
│   │   └── oauth_guard.py                       # BDIScopeGuardMiddleware + BDITokenVerifier
│   ├── store/
│   │   ├── base.py                              # Interface abstrata GrantStore
│   │   ├── memory.py                            # MemoryGrantStore (limpeza automática de TTL)
│   │   └── redis_store.py                       # RedisGrantStore (redis.asyncio + EXPIRE nativo)
│   └── router/
│       ├── broker.py                            # BDIRouter (Session Broker Hub-and-Spoke)
│       └── policy.py                            # RoutePolicy, AllowAllRoutePolicy, ACLRoutePolicy
├── examples/
│   ├── deterministic_omnichannel.py             # Caso real sem IA: Omnichannel <-> Billing Worker
│   └── studio_router_mesh.py                    # Caso real multi-agente: Voz <-> Router <-> AutoCAD
└── tests/
    └── test_fastmcp_bdi.py                      # Suíte completa pytest + pytest-asyncio + fakeredis
```

---

## 🧪 Executando os Exemplos e a Suíte de Testes

```bash
# Rodar toda a suíte de testes (P2P, JWKS, Escopos, Replay, max_depth e Redis Router)
uv run pytest -v

# Rodar o exemplo 100% determinístico (Omnichannel <-> Billing Worker)
uv run python examples/deterministic_omnichannel.py

# Rodar o exemplo do Estúdio Multi-Agente (Voz Telefonia <-> BDIRouter <-> AutoCAD)
uv run python examples/studio_router_mesh.py
```

---

## 📜 Especificação Aberta e Licença

- Leia a especificação completa do protocolo em **[spec/RFC-0001-BDI-v1.md](./spec/RFC-0001-BDI-v1.md)**.
- Distribuído sob a licença **Apache 2.0** — livre para uso comercial, extensão e implementação em outras linguagens (TypeScript, Go, Rust).
