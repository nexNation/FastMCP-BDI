# Arquitectura y Router Agnóstico (`BDIRouter`)

`FastMCP-BDI` separa por completo el **enrutamiento agnóstico del protocolo** de la **lógica de negocio de cada aplicación**.

---

## Las 4 Primitivas Universales del Núcleo

1. **Identidad y Descubrimiento Neutro (`PeerCard`):** Cada nodo publica `/.well-known/mcp-bdi.json` declarando capacidades técnicas (`peer_id`, `mcp_endpoint`, `auth_algorithms`, `jwks_uri`, `callback_tools`).
2. **Sobre de Concesión Inversa (`InitiativeGrant`):** Concesión autosuficiente con `grant_id`, `correlation_id`, `callback_uri`, `access_token`, `allowed_scopes`, `expires_at`, `max_depth`, `single_use` y `expected_output_schema`.
3. **Primitivas de Ciclo de Vida (`bdi__*`):** Herramientas integradas (`bdi__register_grant`, `bdi__revoke_grant`, `bdi__grant_status`) y soporte inline en el handshake (`capabilities.experimental["mcp.bdi"]`).
4. **Session Broker Basado en Alcances (`BDIRouter`):** Conmutador puro de mensajes y validador OAuth/ACL sin reglas de dominio incrustadas.

---

## Topología Hub-and-Spoke con `BDIRouter`

```mermaid
flowchart LR
    V["📞 Agente de Voz<br/>(Latencia en ms)"]
    O["💬 Gateway Omnicanal<br/>(Determinista)"]
    R{{"🛡️ BDIRouter<br/>ACLRoutePolicy + Proxy Grants<br/>Memory / Redis Store"}}
    C["📐 Estación AutoCAD<br/>(Detrás de NAT / Tarea Larga)"]
    W["⚙️ Worker por Lotes<br/>(Jobs Asíncronos)"]

    V -- "1. bdi__delegate + Grant Original" --> R
    O -- "1. bdi__delegate + Grant Original" --> R
    R -- "2. Proxy Grant (callback_uri = Router)" --> C
    R -- "2. Proxy Grant (callback_uri = Router)" --> W
    C -. "3. bdi__router_callback" .-> R
    W -. "3. bdi__router_callback" .-> R
    R -. "4. Relay verificado al Emisor" .-> V
    R -. "4. Relay verificado al Emisor" .-> O
```

### Ventajas Clave de `BDIRouter`

- **Aislamiento Total de Red y Credenciales:** Cuando el Nodo A delega en el Nodo B a través de `BDIRouter`, el router guarda `proxy_grant_id -> caller_grant` en Redis/Memoria y emite un **Proxy Grant** apuntando `callback_uri` al **propio Router**. El Nodo B jamás conoce la URL privada ni el token original del Nodo A.
- **Traducción de Ritmo (Despacho No Bloqueante):** Con `async_dispatch=True`, `router.delegate(...)` devuelve un recibo `accepted` (`task_id`, `route_id`, `correlation_id`) en ~1 ms.
- **Bus Declarativo de Eventos (`bdi__subscribe` / `bdi__publish_event`):** Reemplaza los webhooks REST punto a punto con suscripciones respaldadas por `InitiativeGrant`, aislamiento `tenant_id`, filtros y *fan-out* multiconector, persistidas en `MemoryGrantStore`, `SQLiteGrantStore` o `RedisGrantStore`.
- **Gobernanza Declarativa (`ACLRoutePolicy`):**

```python
from fastmcp_bdi import ACLRoutePolicy, BDIRouter

policy = ACLRoutePolicy({
    "voice-agent": {"autocad-agent": {"generate_floorplan"}},
    "omnichannel": {"billing-worker": {"*"}},
})

router = BDIRouter(
    "Studio-Router",
    peer_id="studio-router",
    public_uri="https://router.internal/mcp",
    stateless_jwe=True,
    sealing_secret="secreto-cluster-32-bytes-jwe-a256gcm",
    policy=policy,
)
```

---

## Enrutamiento 100% Stateless con Sealed JWE (`RouteSealer` — `v0.2.0+`)

Por defecto (`stateless_jwe=True`), `BDIRouter` cifra el `MediatedRouteRecord` dentro del propio JWT del Proxy Grant mediante **RFC 7516 JWE (`alg=dir`, `enc=A256GCM`)**:

- **Cero Redis / Cero Base de Datos Obligatoria:** Aunque el contenedor de `BDIRouter` se reinicie o escale en 50 réplicas *serverless* (Cloud Run / Kubernetes), cualquier réplica con `sealing_secret` descifra el JWE en `< 0.1 ms` en RAM y entrega el retorno.
- **Aislamiento Ciego:** El worker recibe un cifrado opaco AES-256-GCM (`bdi_jwe`) y nunca conoce la URL privada del emisor.

---

## Almacenes Conectables (`GrantStore`) y Bus Declarativo de Eventos

| Almacén | Ideal Para | Mecanismo TTL |
|---|---|---|
| `RouteSealer` (JWE `A256GCM`) | Proxy Grants *stateless* / *serverless* (cero BD, cero Redis) | `exp` criptográfico autenticado |
| `KeyValueGrantStore` (`FileTreeStore` / 20+ stores) | **Persistencia 100% Python puro en disco** (`KeyValueGrantStore.from_filetree()`) o nube (Firestore, DynamoDB, Postgres, S3, Valkey) vía `py-key-value-aio` nativo de FastMCP | TTL nativo de `AsyncKeyValue` |
| `MemoryGrantStore` | Desarrollo local y pruebas | `asyncio.Lock` + purga TTL |
| `SQLiteGrantStore` | Servidor único resiliente a reinicios (`sqlite3` stdlib) | SQLite WAL + índice `expires_ts` |
| `RedisGrantStore` | Clústeres distribuidos de alto rendimiento | `SET EX` + `SET NX` atómico |

Además, `BDIRouter` incluye un **Bus Declarativo de Eventos** (`bdi__subscribe`, `bdi__unsubscribe`, `bdi__list_subscriptions`, `bdi__publish_event`) con *fan-out* multisuscriptor y filtros sin webhooks estáticos.

---

## 🤖 Plantilla Markdown para IAs (`BDIRouter` y Arquitectura Multinodo)

````markdown
# Tarea para IA: Arquitectar e Implementar un Router BDIRouter Stateless JWE Cero-Redis (v0.2.0)
Contexto: https://nexNation.github.io/FastMCP-BDI/llms-full.txt

1. INSTALACIÓN:
   `uv add "fastmcp-bdi @ git+https://github.com/nexNation/FastMCP-BDI.git"`
2. IMPLEMENTACIÓN:
   - Instancia `BDIRouter(name, peer_id=..., public_uri=..., stateless_jwe=True, sealing_secret="...", store=KeyValueGrantStore.from_filetree("./.bdi_state"), policy=ACLRoutePolicy({...}))`.
   - Registra cada nodo especialista con `await router.register_peer(peer_id=..., mcp_endpoint=..., capabilities=[...])`.
   - Delega tareas largas con `await router.delegate(..., async_dispatch=True)` y haz que los workers invoquen `bdi__router_callback` (o usa `bdi__subscribe`/`bdi__publish_event`).
3. DOCUMENTACIÓN:
   - Incluye diagrama Mermaid Hub-and-Spoke, matriz completa `ACLRoutePolicy` y trazabilidad `correlation_id` en la documentación Markdown.
````
