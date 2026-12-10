<div align="center">

# ⚡ FastMCP-BDI

### **Protocolo de Iniciativa Bidirecional (`mcp-bdi/1.0`) para FastMCP 4.2+**

*O elo perdido entre o **Model Context Protocol (MCP)** e a autonomia **Agent-to-Agent (A2A)** — transformando servidores MCP passivos em nós simétricos capazes de assumir a iniciativa, com contratos de retorno assinados no consumo, escopos OAuth/JWT zero-trust e roteamento multi-nó agnóstico.*

<p>
  <strong>🌐 Idioma:</strong>
  <a href="./README.md">English</a> ·
  <b>Português (BR)</b> ·
  <a href="./README.es.md">Español</a> ·
  <a href="./README.de.md">Deutsch</a>
  &nbsp;|&nbsp;
  <strong>📖 Site de Documentação:</strong>
  <a href="https://nexnation.github.io/FastMCP-BDI/">EN</a> ·
  <a href="https://nexnation.github.io/FastMCP-BDI/pt/">PT</a> ·
  <a href="https://nexnation.github.io/FastMCP-BDI/es/">ES</a> ·
  <a href="https://nexnation.github.io/FastMCP-BDI/de/">DE</a>
  &nbsp;|&nbsp;
  <strong>📂 Pasta Docs:</strong>
  <a href="./docs/README.md">Índice</a>
</p>

[![Release](https://img.shields.io/badge/release-v0.2.0-EC4899?style=for-the-badge)](https://github.com/nexNation/FastMCP-BDI/releases/tag/v0.2.0)
[![Protocol](https://img.shields.io/badge/protocol-mcp--bdi%2F1.0-7C3AED?style=for-the-badge)](./spec/RFC-0001-BDI-v1.md)
[![FastMCP](https://img.shields.io/badge/FastMCP-4.2%2B-0EA5E9?style=for-the-badge)](https://github.com/PrefectHQ/fastmcp)
[![Python](https://img.shields.io/badge/Python-3.11%2B-2563EB?style=for-the-badge&logo=python&logoColor=white)](./pyproject.toml)
[![Security](https://img.shields.io/badge/Zero--Trust-OAuth%20%2F%20Ed25519%20JWT-10B981?style=for-the-badge)](./docs/pt/security.md)
[![License](https://img.shields.io/badge/License-Apache_2.0-F59E0B?style=for-the-badge)](./LICENSE)

</div>

---

## ✨ Novidades da `v0.2.0` — Arquitetura Zero-Redis e Desacoplamento

- **🔐 Roteador *Stateless* com Sealed JWE (`RouteSealer` — RFC 7516 `A256GCM`):** O `BDIRouter(..., stateless_jwe=True)` criptografa e autentica a rota original (`MediatedRouteRecord`) dentro do próprio JWT do Proxy Grant (`bdi_jwe`). Os workers continuam 100% cegos às URLs/tokens internos do chamador, e o Roteador sobrevive a *cold restarts* ou 50+ réplicas *serverless* (Cloud Run / Kubernetes / Lambda) **sem exigir Redis nem banco de dados**.
- **🗄️ `KeyValueGrantStore` (20+ Backends Nativos via FastMCP `py-key-value-aio`):** Inclui **`KeyValueGrantStore.from_filetree("./.bdi_state")`** (persistência em disco **100% Python puro** com expiração TTL nativa, sem daemon C) e suporte direto a Firestore, DynamoDB, PostgreSQL, S3, Valkey, Vault, `SQLiteGrantStore` e `RedisGrantStore`.
- **📡 Barramento Declarativo de Eventos (`bdi__subscribe` / `bdi__publish_event`):** Pub/Sub baseado em Grants com tópicos glob (`message.*`), isolamento `tenant_id`, filtros e *fan-out* multi-assinante eliminando webhooks estáticos.
- **🛡️ `BDIASGIMiddleware` Puro e CI Canário:** Guarda de perímetro ASGI HTTP/JSON-RPC independente de framework (protege Starlette, FastAPI ou SDK oficial `mcp` sem acoplamento às classes internas de middleware do FastMCP `>=4.2.0,<5.0.0`).

---

## 🚀 Por que o FastMCP-BDI existe?

O **MCP tradicional** já possui *mensagens* bidirecionais (JSON-RPC 2.0), mas sofre de uma limitação arquitetural fundamental: **a iniciativa de sessão é estritamente assimétrica**.

> No MCP puro, o servidor nunca "acorda" sozinho para iniciar uma conversa com quem o chamou. Se a conexão HTTP cair ou se uma tarefa demorar 40 minutos (renderizar uma planta no AutoCAD, emitir um lote bancário, concluir uma pesquisa web profunda ou aguardar aprovação humana), o lado chamado fica mudo sem um protocolo externo de webhooks improvisados.

O **FastMCP-BDI** resolve a **Iniciativa Bidirecional** sem criar um protocolo proprietário incompatível e sem precisar alterar o núcleo do FastMCP:

1. **Entrega do Contrato no Consumo (`InitiativeGrant`):** Ao acionar um serviço ou agente, quem consome já entrega no payload uma **Concessão de Iniciativa Reversa** contendo endpoint de retorno, token JWT assinado com TTL, escopo exato de tools permitidas e o `expected_output_schema` exigido na resposta.
2. **Desacoplamento Total de Tempo e Conexão:** O nó chamado devolve o ACK em milissegundos e libera a conexão. Segundos ou horas depois, **os papéis se invertem**: o nó chamado instancia um cliente MCP autenticado, abre uma nova sessão contra o chamador (ou Roteador) e executa o contrato de retorno.
3. **100% Agnóstico a IA (Barramento Híbrido Determinístico + Agêntico):** Um sistema sem nenhuma IA (como um **Chat Omnichannel**, **ERP** ou **Worker de Faturamento**) fala exatamente a mesma língua contratual que um **Agente de Voz em Telefonia** ou um **Agente Especialista de Engenharia**. Zero URLs chumbadas no código, zero arquiteturas duplicadas.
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
| Roteador central com isolamento NAT (`BDIRouter`) | ❌ | ❌ | ✅ **(Stateless JWE `A256GCM` — Zero Redis obrigatório!)** |
| Barramento Declarativo Pub/Sub (`bdi__subscribe`) | ❌ | ❌ *(ponto-a-ponto)* | ✅ **(Fan-out multi-assinante + filtros)** |
| Persistência Plugável (`AsyncKeyValue` / `FileTree` / `Redis`) | ❌ | ❌ | ✅ **(20+ backends nativos do FastMCP `py-key-value-aio`)** |
| Middleware ASGI puro independente de framework | ❌ | ❌ | ✅ **(`BDIASGIMiddleware` + trava SemVer `<5.0.0`)** |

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

### 2. Topologia Hub-and-Spoke com `BDIRouter`

```mermaid
flowchart LR
    V["📞 Agente de Voz<br/>(Baixa Latência)"]
    O["💬 Chat Omnichannel<br/>(100% Determinístico)"]
    R{{"🛡️ BDIRouter (v0.2)<br/>Stateless JWE A256GCM<br/>FileTree / 20+ KV Stores"}}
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

---

## ⚡ Início Rápido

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
        """Ferramenta interna: 100% INVISÍVEL para tokens de Grant BDI!"""
        return "reset"

    @omni.callback_tool
    async def on_invoice_ready(ticket_id: str, pdf_url: str) -> dict[str, str]:
        print(f"✅ Boleto entregue no ticket {ticket_id}: {pdf_url}")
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

        # Quando o job termina, o Worker ASSUME A INICIATIVA e abre sessão reversa:
        ack = await worker.initiate_reverse_call(
            grant_id=grant.grant_id,
            target_tool="on_invoice_ready",
            arguments={"ticket_id": "TKT-9042", "pdf_url": "https://cdn.local/9042.pdf"},
        )
        print("Resposta do Omnichannel:", ack)

asyncio.run(demo())
```

### `BDIRouter` *Stateless* Zero-Redis + Persistência 100% Python (`v0.2.0`)

```python
from fastmcp_bdi import ACLRoutePolicy, BDIRouter, KeyValueGrantStore

router = BDIRouter(
    "Studio-Mesh-Router",
    peer_id="studio-router",
    public_uri="https://router.studio.internal/mcp",
    stateless_jwe=True,  # Rotas seladas com RFC 7516 A256GCM -> sobrevive a restarts sem Redis!
    sealing_secret="segredo-cluster-32-bytes-jwe-a256gcm",
    store=KeyValueGrantStore.from_filetree("./.bdi_state"),  # 100% Python puro (ou Firestore/Postgres/Redis)
    policy=ACLRoutePolicy({
        "voice-agent": {"autocad-agent": {"generate_floorplan"}},
    }),
)

app = router.http_app(path="/mcp")
```

---

## 🛡️ Segurança Zero-Trust (Anti-*Confused Deputy*)

- **Descoberta Aberta e JWKS Assimétrico:** Todo nó expõe `GET /.well-known/mcp-bdi.json` (`PeerCard`) e `GET /.well-known/jwks.json` (chaves públicas RFC 7517 `Ed25519` / `RSA`).
- **Menor Privilégio Dinâmico (`tools/list`):** Um parceiro autenticado via `InitiativeGrant` enxerga **exclusivamente** as ferramentas autorizadas em `allowed_scopes`.
- **Proteção Atômica `single_use`:** No Redis (`SET NX EX`) ou em memória, bloqueia qualquer tentativa de *replay* mesmo sob concorrência.
- **Anti-Transitividade (`max_depth`):** Por padrão `max_depth=0` (impede que o Nó B repasse a concessão para um Nó C). Quando `max_depth > 0`, `subdelegate_grant()` exige redução estrita de escopo e teto de expiração.

---

## 🧪 Testes e Exemplos

```bash
uv run pytest -v
uv run python examples/deterministic_omnichannel.py
uv run python examples/studio_router_mesh.py
```

---

## 🤖 Blueprint em Markdown para IAs (Instalação, Implementação e Documentação)

Este repositório inclui nativamente [`AGENTS.md`](./AGENTS.md), [`skills/fastmcp-bdi/SKILL.md`](./skills/fastmcp-bdi/SKILL.md), [`llms.txt`](./llms.txt) e [`llms-full.txt`](./llms-full.txt). Copie e cole o bloco Markdown abaixo em qualquer agente de IA (Antigravity, Claude Code, Cursor, Copilot, Codex) para instalar, implementar e documentar projetos com `FastMCP-BDI`:

````markdown
# Instruções para Agente de IA — FastMCP-BDI v0.2.0 (`mcp-bdi/1.0`)
Contexto completo: https://nexNation.github.io/FastMCP-BDI/llms-full.txt | Regras: AGENTS.md

1. INSTALAÇÃO:
   - Padrão Zero-Infra (já inclui JWE Sealer + FileTreeStore 100% Python):
     `uv add "fastmcp-bdi @ git+https://github.com/nexNation/FastMCP-BDI.git"`
   - Extra opcional para cluster Redis:
     `uv add "fastmcp-bdi[redis] @ git+https://github.com/nexNation/FastMCP-BDI.git"`
   - Skill opcional para o agente: copie `skills/fastmcp-bdi/SKILL.md` para `~/.agents/skills/fastmcp-bdi/SKILL.md`.

2. IMPLEMENTAÇÃO:
   - Use `FastMCPBDI(name, peer_id=..., public_uri=...)` nos nós (nunca crie webhooks REST improvisados).
   - Marque ferramentas receptoras de retorno reverso com `@peer.callback_tool`.
   - Emita a concessão no consumo via `await caller.issue_grant(allowed_scopes=[...], ttl_seconds=..., single_use=True, expected_output_schema={...})`.
   - Registre no worker (`await worker.register_inbound_grant(grant)`) e inverta a iniciativa em background (`await worker.initiate_reverse_call(grant_id, tool_name, payload)`).
   - Para topologias multi-nó ou atrás de NAT, use `BDIRouter(..., stateless_jwe=True, sealing_secret="...")` + `ACLRoutePolicy` (zero Redis obrigatório!) e opcionalmente `KeyValueGrantStore.from_filetree("./.bdi_state")` (ou qualquer um dos 20+ backends `AsyncKeyValue`). Workers acionam `bdi__router_callback`.
   - Em apps Starlette/FastAPI/MCP-SDK puros, envolva com `BDIASGIMiddleware`.
   - Teste em memória sobre Streamable HTTP real com `VirtualBDIMesh` (`fastmcp_bdi.testing`).

3. DOCUMENTAÇÃO:
   - Documente `peer_id`, URL `/.well-known/mcp-bdi.json`, contratos das `@peer.callback_tool`, `expected_output_schema` e matriz `ACLRoutePolicy`.
   - Ao contribuir neste repositório, mantenha paridade nos 4 idiomas (EN, PT-BR, ES, DE) e valide com `uv run pytest -v && uv run mkdocs build --strict`.
````

---

## 📜 Documentação e Licença

- **Documentação Completa (EN / PT / ES / DE):** [https://nexNation.github.io/FastMCP-BDI/pt/](https://nexNation.github.io/FastMCP-BDI/pt/)
- **Especificação Formal Aberta:** [spec/RFC-0001-BDI-v1.md](./spec/RFC-0001-BDI-v1.md)
- **Licença:** [Apache 2.0](./LICENSE) — Copyright © 2026 nexNation
