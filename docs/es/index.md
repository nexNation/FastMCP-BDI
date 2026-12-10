# FastMCP-BDI (`mcp-bdi/1.0` — `v0.2.0`)

**Iniciativa Simétrica de Sesión, Contratos de Retorno en el Consumo y Enrutamiento Multinodo *Stateless* Cero-Redis para FastMCP 4.2+.**

!!! success "Novedades de v0.2.0 — Arquitectura Cero-Redis y Desacoplamiento"
    - **Router *Stateless* Sealed JWE (`RouteSealer` RFC 7516 `A256GCM`):** `BDIRouter(..., stateless_jwe=True)` cifra la ruta original dentro del JWT del Proxy Grant — sobreviviendo a reinicios y 50+ réplicas *serverless* **sin Redis ni base de datos**.
    - **`KeyValueGrantStore` (20+ Backends Nativos):** `KeyValueGrantStore.from_filetree("./.bdi_state")` ofrece **persistencia en disco 100% Python puro** con TTL, además de Firestore, DynamoDB, PostgreSQL, S3, Valkey, Vault, `SQLiteGrantStore` y `RedisGrantStore`.
    - **Bus Declarativo de Eventos y `BDIASGIMiddleware` Puro:** Fan-out pub/sub (`bdi__subscribe`/`bdi__publish_event`) y guardia ASGI independiente del framework.

---

## El Problema: Mensajes Bidireccionales ≠ Simetría de Iniciativa

El **Model Context Protocol (MCP)** ofrece mensajería JSON-RPC 2.0 bidireccional *mientras una conexión permanece abierta*, pero el inicio de sesión es estrictamente **unilateral**:

1. Solo el **Emisor (Cliente/Host)** puede abrir una sesión (`initialize`).
2. El **Receptor (Servidor)** es pasivo: cuando finaliza la petición HTTP o si una tarea en segundo plano tarda 45 minutos (generar un plano en AutoCAD, procesar un lote bancario, investigación web profunda o aprobación humana), el servidor MCP no tiene un mecanismo nativo, estandarizado y autenticado para "despertar" e iniciar una nueva sesión MCP hacia su socio.

!!! tip "El Cambio de Paradigma de FastMCP-BDI"
    **FastMCP-BDI** resuelve la **Simetría de Iniciativa de Sesión** sobre **FastMCP 4.2+** oficial sin inventar un protocolo propietario incompatible. Cada nodo `FastMCPBDI` actúa simultáneamente como Servidor MCP (aplicando alcances dinámicos OAuth/JWT) y como Cliente MCP autónomo (invirtiendo la iniciativa cuando finaliza un trabajo o evento).

---

## MCP Estándar vs. Webhooks REST vs. FastMCP-BDI

| Capacidad | MCP Estándar | Webhooks REST Tradicionales | **FastMCP-BDI (`mcp-bdi/1.0`)** |
|---|:---:|:---:|:---:|
| Descubrimiento automático (`tools/list`) | ✅ | ❌ | ✅ **(Filtrado dinámicamente por alcance JWT)** |
| Retorno autónomo tras cerrar la sesión | ❌ | ✅ | ✅ |
| Cero URLs quemadas en código | ❌ | ❌ *(configuración estática)* | ✅ **(`InitiativeGrant` efímero)** |
| Validación previa de contrato JSON Schema | ❌ | ❌ *(manual)* | ✅ **(`expected_output_schema`)** |
| Alcances OAuth/JWT con TTL y un solo uso | ❌ | ❌ *(secreto fijo)* | ✅ **(Ed25519 / RS256 / HS256 / JWKS)** |
| Límite anti-transitividad (`max_depth`) | ❌ | ❌ | ✅ **(Previene *Confused Deputy*)** |
| Router agnóstico con aislamiento NAT (`BDIRouter`) | ❌ | ❌ | ✅ **(Stateless JWE `A256GCM` — ¡Cero Redis obligatorio!)** |
| Persistencia Conectable (`AsyncKeyValue` / `FileTree` / `Redis`) | ❌ | ❌ | ✅ **(`FileTree` 100% Python + 20+ Cloud Stores)** |
| Guardia ASGI pura independiente del framework | ❌ | ❌ | ✅ **(`BDIASGIMiddleware` + SemVer `<5.0.0`)** |

---

## Flujo de Iniciativa Simétrica

```mermaid
sequenceDiagram
    autonumber
    participant A as Nodo A (Omnicanal / Agente de Voz)
    participant B as Nodo B (Worker Facturación / AutoCAD)

    Note over A: Emite InitiativeGrant (JWT Ed25519)<br/>allowed_scopes=["on_job_ready"], TTL=30m
    A->>B: tools/call("enqueue_job", payload + grant)
    B-->>A: ACK inmediato {"status": "queued"} (¡Sesión cerrada!)

    Note over B: Ejecución asíncrona prolongada<br/>(segundos, minutos u horas...)

    Note over B: Valida expected_output_schema<br/>¡e INVIERTE LA INICIATIVA!
    B->>A: Abre nueva sesión MCP (Bearer <grant_token>)
    Note over A: BDIScopeGuardMiddleware:<br/>1. Verifica JWT, TTL, aud y revocación<br/>2. Filtra tools/list a allowed_scopes<br/>3. Consume grant si single_use=True
    B->>A: tools/call("on_job_ready", payload_validado)
    A-->>B: {"delivery_status": "ok"}
```

---

## Diseñado para Agentes de IA y Sistemas 100% Deterministas

Al basarse exclusivamente en **contratos JSON Schema** y **concesiones OAuth/JWT**, **la presencia de un LLM es totalmente opcional**:

- **Determinista ↔ Determinista:** Un Gateway de Chat Omnicanal dispara un trabajo de facturación por lotes y recibe el PDF de forma asíncrona sin registrar webhooks estáticos.
- **Agente de IA ↔ Determinista:** Un Agente Telefónico de Voz activa un proceso ERP y recibe un aviso durante la llamada (o lanza una llamada saliente si la conversación terminó dentro del TTL).
- **Agente de IA ↔ Agente de IA:** Agentes especializados colaboran mediante `BDIRouter` con gobernanza ACL centralizada y trazabilidad `correlation_id`.

---

## 🤖 Plantilla Markdown para IAs (Resumen y Bootstrap)

Copia y pega este bloque Markdown en tu agente de IA para iniciar `FastMCP-BDI` en cualquier proyecto:

````markdown
# Tarea para IA: Bootstrap FastMCP-BDI (`mcp-bdi/1.0`)
Referencia completa para LLMs: https://nexNation.github.io/FastMCP-BDI/llms-full.txt

- Instalación: `uv add "fastmcp-bdi @ git+https://github.com/nexNation/FastMCP-BDI.git"`
- Reemplaza servidores MCP pasivos o webhooks improvisados por `FastMCPBDI(name, peer_id=..., public_uri=...)`.
- Usa `@peer.callback_tool` para callbacks asíncronos, `issue_grant()` en el consumo e `initiate_reverse_call()` al finalizar tareas.
- Documenta `peer_id`, endpoints `/.well-known/mcp-bdi.json` y contratos JSON Schema en `README.md` y `AGENTS.md`.
````
