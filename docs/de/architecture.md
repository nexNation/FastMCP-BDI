# Architektur & Agnostischer Router (`BDIRouter`)

`FastMCP-BDI` trennt **domänenagnostisches Protokoll-Routing** strikt von der **Geschäftslogik der Anwendungen**.

---

## Die 4 Universellen Kernprimitive

1. **Neutrale Identität & Erkennung (`PeerCard`):** Jeder Knoten veröffentlicht `/.well-known/mcp-bdi.json` mit technischen Fähigkeiten (`peer_id`, `mcp_endpoint`, `auth_algorithms`, `jwks_uri`, `callback_tools`).
2. **Reverse-Initiative-Umschlag (`InitiativeGrant`):** Eigenständige Berechtigung mit `grant_id`, `correlation_id`, `callback_uri`, `access_token`, `allowed_scopes`, `expires_at`, `max_depth`, `single_use` und `expected_output_schema`.
3. **Lebenszyklus-Primitive (`bdi__*`):** Integrierte Protokoll-Tools (`bdi__register_grant`, `bdi__revoke_grant`, `bdi__grant_status`) sowie Inline-Handshake-Unterstützung (`capabilities.experimental["mcp.bdi"]`).
4. **Scope-basierter Session Broker (`BDIRouter`):** Reiner Nachrichten-Switch und OAuth/ACL-Wächter ohne eingebettete Geschäftslogik.

---

## Hub-and-Spoke-Topologie mit `BDIRouter`

```mermaid
flowchart LR
    V["📞 Sprachagent<br/>(Latenz in ms)"]
    O["💬 Omnichannel-Gateway<br/>(Deterministisch)"]
    R{{"🛡️ BDIRouter<br/>ACLRoutePolicy + Proxy Grants<br/>Memory / Redis Store"}}
    C["📐 AutoCAD-Workstation<br/>(Hinter NAT / Langläufer)"]
    W["⚙️ Batch-Worker<br/>(Asynchrone Jobs)"]

    V -- "1. bdi__delegate + Ursprungs-Grant" --> R
    O -- "1. bdi__delegate + Ursprungs-Grant" --> R
    R -- "2. Proxy Grant (callback_uri = Router)" --> C
    R -- "2. Proxy Grant (callback_uri = Router)" --> W
    C -. "3. bdi__router_callback" .-> R
    W -. "3. bdi__router_callback" .-> R
    R -. "4. Geprüftes Relay zum Aufrufer" .-> V
    R -. "4. Geprüftes Relay zum Aufrufer" .-> O
```

### Zentrale Vorteile des `BDIRouter`

- **Vollständige Netzwerk- & Anmeldedaten-Isolierung:** Wenn Knoten A über `BDIRouter` an Knoten B delegiert, speichert der Router `proxy_grant_id -> caller_grant` in Redis/Speicher und stellt einen **Proxy Grant** aus, dessen `callback_uri` ausschließlich auf den **Router selbst** zeigt. Knoten B erfährt niemals die interne Adresse oder das Original-Token von Knoten A.
- **Geschwindigkeitsentkopplung (Nicht-blockierender Dispatch):** Mit `async_dispatch=True` liefert `router.delegate(...)` in ~1 ms eine `accepted`-Quittung (`task_id`, `route_id`, `correlation_id`).
- **Deklarative Matrix-Governance (`ACLRoutePolicy`):**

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
    policy=policy,
)
```
