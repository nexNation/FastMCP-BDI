<div align="center">

# ⚡ FastMCP-BDI

### **Protocolo de Iniciativa Bidireccional (`mcp-bdi/1.0`) para FastMCP 4.2+**

*El eslabón perdido entre el **Model Context Protocol (MCP)** y la autonomía **Agent-to-Agent (A2A)** — transformando servidores MCP pasivos en nodos simétricos capaces de tomar la iniciativa de sesión, con contratos de retorno firmados en el consumo, alcances OAuth/JWT zero-trust y enrutamiento multinodo agnóstico.*

<p>
  <strong>🌐 Idioma:</strong>
  <a href="./README.md">English</a> ·
  <a href="./README.pt-BR.md">Português (BR)</a> ·
  <b>Español</b> ·
  <a href="./README.de.md">Deutsch</a>
  &nbsp;|&nbsp;
  <strong>📖 Sitio de Documentación:</strong>
  <a href="https://nexnation.github.io/FastMCP-BDI/">EN</a> ·
  <a href="https://nexnation.github.io/FastMCP-BDI/pt/">PT</a> ·
  <a href="https://nexnation.github.io/FastMCP-BDI/es/">ES</a> ·
  <a href="https://nexnation.github.io/FastMCP-BDI/de/">DE</a>
  &nbsp;|&nbsp;
  <strong>📂 Carpeta Docs:</strong>
  <a href="./docs/README.md">Índice</a>
</p>

[![Release](https://img.shields.io/badge/release-v0.2.0-EC4899?style=for-the-badge)](https://github.com/nexNation/FastMCP-BDI/releases/tag/v0.2.0)
[![Protocol](https://img.shields.io/badge/protocol-mcp--bdi%2F1.0-7C3AED?style=for-the-badge)](./spec/RFC-0001-BDI-v1.md)
[![FastMCP](https://img.shields.io/badge/FastMCP-4.2%2B-0EA5E9?style=for-the-badge)](https://github.com/PrefectHQ/fastmcp)
[![Python](https://img.shields.io/badge/Python-3.11%2B-2563EB?style=for-the-badge&logo=python&logoColor=white)](./pyproject.toml)
[![Security](https://img.shields.io/badge/Zero--Trust-OAuth%20%2F%20Ed25519%20JWT-10B981?style=for-the-badge)](./docs/es/security.md)
[![License](https://img.shields.io/badge/License-Apache_2.0-F59E0B?style=for-the-badge)](./LICENSE)

</div>

---

## ✨ Novedades de `v0.2.0` — Arquitectura Cero-Redis y Desacoplamiento

- **🔐 Router *Stateless* con Sealed JWE (`RouteSealer` — RFC 7516 `A256GCM`):** `BDIRouter(..., stateless_jwe=True)` cifra la ruta original dentro del propio JWT del Proxy Grant (`bdi_jwe`), sobreviviendo a reinicios en frío y escalado *serverless* multiréplica **sin requerir Redis ni base de datos**.
- **🗄️ `KeyValueGrantStore` (20+ Backends Nativos vía FastMCP `py-key-value-aio`):** Incluye **`KeyValueGrantStore.from_filetree("./.bdi_state")`** (persistencia en disco 100% Python puro con TTL) más soporte para Firestore, DynamoDB, PostgreSQL, S3, Valkey, Vault, `SQLiteGrantStore` y `RedisGrantStore`.
- **📡 Bus Declarativo de Eventos (`bdi__subscribe` / `bdi__publish_event`):** Pub/Sub con *fan-out* multisuscriptor reemplazando webhooks estáticos.
- **🛡️ `BDIASGIMiddleware` Puro:** Guardia ASGI HTTP/JSON-RPC independiente del framework (`fastmcp>=4.2.0,<5.0.0`).

---

## 🚀 ¿Por qué existe FastMCP-BDI?

El **MCP estándar** ya admite *mensajes* bidireccionales (JSON-RPC 2.0) mientras la conexión permanece abierta, pero tiene una limitación arquitectónica fundamental: **la iniciativa de sesión es estrictamente asimétrica**.

> En MCP puro, un servidor nunca "despierta" por sí solo para iniciar una conversación con quien lo llamó. Si la sesión HTTP se cierra o una tarea tarda 40 minutos (renderizar un plano en AutoCAD, procesar un lote bancario, ejecutar investigación web profunda o esperar aprobación humana), el nodo llamado no dispone de una vía nativa, estandarizada y autenticada para **asumir la iniciativa** y responder.

**FastMCP-BDI** habilita la **Iniciativa Bidireccional Simétrica** sin crear un protocolo propietario incompatible y sin modificar el núcleo interno de FastMCP:

1. **Entrega del Contrato en el Consumo (`InitiativeGrant`):** Al invocar un servicio o agente, el consumidor entrega una **Concesión de Iniciativa Inversa** con el endpoint de retorno, un token OAuth/JWT con TTL, la lista estricta de herramientas permitidas y un `expected_output_schema` opcional.
2. **Desacoplamiento Total de Tiempo y Conexión:** El nodo receptor responde con un ACK en milisegundos y libera la conexión. Segundos u horas después, **los roles se invierten**: el nodo receptor abre una nueva sesión MCP autenticada contra el emisor (o un Router) y cumple el contrato de retorno.
3. **100% Agnóstico a la IA (Bus Híbrido Determinista + Agéntico):** Sistemas sin IA (**Chat Omnicanal**, **ERP**, **Workers por lotes**) hablan exactamente el mismo lenguaje contractual que un **Agente Telefónico de Voz** o un **Agente de Ingeniería CAD**. Cero URLs fijas en el código, cero arquitecturas duplicadas.
4. **Retrocompatibilidad Total (Graceful Degradation):** Cualquier cliente MCP tradicional (Claude Desktop, Cursor, IDEs, SDK oficial) se conecta a un nodo `FastMCPBDI` sin romper nada.

---

## 📊 MCP Estándar vs. Webhooks REST vs. FastMCP-BDI

| Capacidad | MCP Estándar | Webhooks REST Tradicionales | **FastMCP-BDI (`mcp-bdi/1.0`)** |
|---|:---:|:---:|:---:|
| Descubrimiento automático de esquemas (`tools/list`) | ✅ | ❌ | ✅ **(¡Filtrado dinámicamente por token!)** |
| Iniciativa autónoma tras cerrar la sesión | ❌ | ✅ | ✅ |
| Cero URLs quemadas en código | ❌ | ❌ *(registro previo estático)* | ✅ **(`InitiativeGrant` efímero)** |
| Contrato de retorno validado con JSON Schema | ❌ | ❌ *(manual)* | ✅ **(`expected_output_schema`)** |
| Alcance OAuth/JWT por tarea con TTL y un solo uso | ❌ | ❌ *(secreto estático)* | ✅ **(Ed25519 / RS256 / HS256 / JWKS)** |
| Control anti-transitividad (`max_depth`) | ❌ | ❌ | ✅ **(Protección *Confused Deputy*)** |
| Router central con aislamiento NAT (`BDIRouter`) | ❌ | ❌ | ✅ **(Stateless JWE `A256GCM` — ¡Cero Redis obligatorio!)** |
| Bus Declarativo Pub/Sub (`bdi__subscribe`) | ❌ | ❌ *(punto a punto)* | ✅ **(Fan-out multisuscriptor + filtros)** |
| Persistencia Conectable (`AsyncKeyValue` / `FileTree` / `Redis`) | ❌ | ❌ | ✅ **(20+ backends nativos de FastMCP `py-key-value-aio`)** |
| Guardia ASGI pura independiente del framework | ❌ | ❌ | ✅ **(`BDIASGIMiddleware` + límite SemVer `<5.0.0`)** |

---

## 🏗️ Arquitectura

```mermaid
sequenceDiagram
    autonumber
    participant A as Nodo A (Omnicanal / Agente de Voz)
    participant B as Nodo B (Worker Facturación / AutoCAD)

    Note over A: Emite InitiativeGrant (JWT Ed25519)<br/>allowed_scopes=["on_job_ready"], TTL=30m
    A->>B: tools/call("enqueue_job", payload + grant)
    B-->>A: ACK inmediato {"status": "queued"} (¡Sesión cerrada!)

    Note over B: Procesamiento pesado asíncrono<br/>(segundos, minutos u horas...)

    Note over B: Valida expected_output_schema localmente<br/>¡e INVIERTE LA INICIATIVA!
    B->>A: Abre nueva sesión MCP (Bearer <grant_token>)
    Note over A: BDIScopeGuardMiddleware:<br/>1. Verifica JWT, TTL, aud y revocación<br/>2. Oculta tools internas en tools/list<br/>3. Consume grant (si single_use=True)
    B->>A: tools/call("on_job_ready", resultado_validado)
    A-->>B: {"delivery_status": "ok"}
```

---

## ⚡ Inicio Rápido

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

    @omni.callback_tool
    async def on_invoice_ready(ticket_id: str, pdf_url: str) -> dict[str, str]:
        print(f"✅ Factura entregada en {ticket_id}: {pdf_url}")
        return {"status": "delivered"}

    worker = FastMCPBDI("BillingWorker", peer_id="billing-01", public_uri="http://billing.local/mcp")

    async with VirtualBDIMesh(omni, worker):
        grant = await omni.issue_grant(
            allowed_scopes=["on_invoice_ready"],
            subject_peer_id="billing-01",
            ttl_seconds=600,
            single_use=True,
        )
        await worker.register_inbound_grant(grant)

        ack = await worker.initiate_reverse_call(
            grant_id=grant.grant_id,
            target_tool="on_invoice_ready",
            arguments={"ticket_id": "TKT-9042", "pdf_url": "https://cdn.local/9042.pdf"},
        )
        print("Respuesta:", ack)

asyncio.run(demo())
```

---

## 🛡️ Seguridad Zero-Trust (Anti-*Confused Deputy*)

- **Descubrimiento y JWKS Asimétrico:** Cada nodo publica `GET /.well-known/mcp-bdi.json` y `GET /.well-known/jwks.json` (`Ed25519` / `RSA`).
- **Mínimo Privilegio Dinámico (`tools/list`):** Un par autenticado con `InitiativeGrant` **solo descubre** las herramientas incluidas en `allowed_scopes`.
- **Consumo Atómico `single_use`:** Evita ataques de repetición (*replay*) tanto en memoria como en Redis (`SET NX EX`).
- **Anti-Transitividad (`max_depth`):** Por defecto `max_depth=0`, impidiendo reenviar la autorización a terceros sin permiso explícito.

---

## 🤖 Plantilla Markdown para IAs (Instalación, Implementación y Documentación)

Este repositorio incluye [`AGENTS.md`](./AGENTS.md), [`skills/fastmcp-bdi/SKILL.md`](./skills/fastmcp-bdi/SKILL.md), [`llms.txt`](./llms.txt) y [`llms-full.txt`](./llms-full.txt). Copia y pega este bloque Markdown en cualquier agente de IA (Antigravity, Claude Code, Cursor, Copilot, Codex):

````markdown
# Instrucciones para Agente de IA — FastMCP-BDI v0.2.0 (`mcp-bdi/1.0`)
Contexto completo: https://nexNation.github.io/FastMCP-BDI/llms-full.txt | Reglas: AGENTS.md

1. INSTALACIÓN:
   - Estándar Cero-Infra (incluye JWE Sealer + FileTreeStore 100% Python):
     `uv add "fastmcp-bdi @ git+https://github.com/nexNation/FastMCP-BDI.git"`
   - Extra opcional Redis: `uv add "fastmcp-bdi[redis] @ git+https://github.com/nexNation/FastMCP-BDI.git"`
   - Skill opcional: copia `skills/fastmcp-bdi/SKILL.md` en `~/.agents/skills/fastmcp-bdi/SKILL.md`.

2. IMPLEMENTACIÓN:
   - Usa `FastMCPBDI(name, peer_id=..., public_uri=...)` (nunca construyas webhooks REST ad-hoc).
   - Decora las herramientas receptoras de retorno con `@peer.callback_tool`.
   - Emite concesiones en el consumo con `await caller.issue_grant(allowed_scopes=[...], ttl_seconds=..., single_use=True, expected_output_schema={...})`.
   - Registra el grant en el worker (`await worker.register_inbound_grant(grant)`) e invierte la iniciativa (`await worker.initiate_reverse_call(grant_id, tool_name, payload)`).
   - Para mallas multinodo o tras NAT, usa `BDIRouter(..., stateless_jwe=True, sealing_secret="...")` + `ACLRoutePolicy` (¡cero Redis obligatorio!) y opcionalmente `KeyValueGrantStore.from_filetree("./.bdi_state")`.
   - En apps Starlette/FastAPI/MCP-SDK puras, usa `BDIASGIMiddleware`.
   - Prueba en memoria con `VirtualBDIMesh` (`fastmcp_bdi.testing`).

3. DOCUMENTACIÓN:
   - Documenta `peer_id`, `/.well-known/mcp-bdi.json`, contratos `@peer.callback_tool`, `expected_output_schema` y matriz `ACLRoutePolicy`.
   - Mantén paridad en los 4 idiomas (EN, PT-BR, ES, DE) y valida con `uv run pytest -v && uv run mkdocs build --strict`.
````

---

## 📜 Documentación y Licencia

- **Documentación Completa (EN / PT / ES / DE):** [https://nexNation.github.io/FastMCP-BDI/es/](https://nexNation.github.io/FastMCP-BDI/es/)
- **Especificación Abierta:** [spec/RFC-0001-BDI-v1.md](./spec/RFC-0001-BDI-v1.md)
- **Licencia:** [Apache 2.0](./LICENSE) — Copyright © 2026 nexNation
