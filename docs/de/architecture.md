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
- **Deklarativer Event-Bus (`bdi__subscribe` / `bdi__publish_event`):** Ersetzt Punkt-zu-Punkt-REST-Webhooks durch `InitiativeGrant`-basierte Abonnements mit `tenant_id`-Mandantentrennung, Filtern und Multi-Subscriber-Fan-out (`MemoryGrantStore`, `SQLiteGrantStore`, `RedisGrantStore`).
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
    stateless_jwe=True,
    sealing_secret="cluster-geheimnis-32-bytes-jwe-a256gcm",
    policy=policy,
)
```

---

## 100 % Stateless-Routing per Sealed JWE (`RouteSealer` — `v0.2.0+`)

Standardmäßig (`stateless_jwe=True`) verschlüsselt `BDIRouter` den `MediatedRouteRecord` direkt im JWT des Proxy Grants per **RFC 7516 JWE (`alg=dir`, `enc=A256GCM`)**:

- **Kein Redis / Keine Datenbank erforderlich:** Selbst nach einem Container-Neustart oder bei 50 *Serverless*-Replikaten (Cloud Run / Kubernetes) entschlüsselt jede Instanz mit `sealing_secret` das JWE in `< 0,1 ms` im RAM und stellt den Rückruf zu.
- **Volle Isolierung:** Der Worker erhält nur ein opakes AES-256-GCM-Chiffrat (`bdi_jwe`) und sieht niemals die interne Aufrufer-URL.

---

## Austauschbare Speicher-Backends (`GrantStore`) & Deklarativer Event-Bus

| Store | Ideal für | TTL-Mechanismus |
|---|---|---|
| `RouteSealer` (JWE `A256GCM`) | *Stateless*- / *Serverless*-Proxy-Grants (kein Redis, keine DB) | Kryptografisches `exp` im JWE |
| `KeyValueGrantStore` (`FileTreeStore` / 20+ Stores) | **100 % reine Python-Dateipersistenz** (`KeyValueGrantStore.from_filetree()`) oder Cloud-KV (Firestore, DynamoDB, Postgres, S3, Valkey) über FastMCPs `py-key-value-aio` | Natives `AsyncKeyValue`-TTL |
| `MemoryGrantStore` | Lokale Entwicklung & Tests | `asyncio.Lock` + TTL-Bereinigung |
| `SQLiteGrantStore` | Einzelserver mit Neustart-Persistenz (`sqlite3` stdlib) | SQLite WAL + `expires_ts`-Index |
| `RedisGrantStore` | Verteilte Hochlast-Cluster | Redis `SET EX` + atomares `SET NX` |

Zusätzlich bietet `BDIRouter` einen **Deklarativen Event-Bus** (`bdi__subscribe`, `bdi__unsubscribe`, `bdi__list_subscriptions`, `bdi__publish_event`) für Multi-Subscriber-Fan-Out ohne klassische REST-Webhooks.

---

## 🤖 Markdown-Blueprint für KI-Agenten (`BDIRouter` & Multi-Knoten-Architektur)

````markdown
# KI-Aufgabe: Zero-Redis Stateless-JWE BDIRouter entwerfen & implementieren (v0.2.0)
Kontext: https://nexNation.github.io/FastMCP-BDI/llms-full.txt

1. INSTALLATION:
   `uv add "fastmcp-bdi @ git+https://github.com/nexNation/FastMCP-BDI.git"`
2. IMPLEMENTIERUNG:
   - `BDIRouter(name, peer_id=..., public_uri=..., stateless_jwe=True, sealing_secret="...", store=KeyValueGrantStore.from_filetree("./.bdi_state"), policy=ACLRoutePolicy({...}))` erstellen.
   - Spezialknoten über `await router.register_peer(peer_id=..., mcp_endpoint=..., capabilities=[...])` registrieren.
   - Langläufer per `await router.delegate(..., async_dispatch=True)` delegieren; Worker rufen `bdi__router_callback` auf (oder `bdi__subscribe`/`bdi__publish_event` für Event-Fan-Out).
3. DOKUMENTATION:
   - Mermaid-Hub-and-Spoke-Diagramm, vollständige `ACLRoutePolicy`-Matrix und `correlation_id`-Auditfelder in den Architektur-Markdown-Dokumenten pflegen.
````
