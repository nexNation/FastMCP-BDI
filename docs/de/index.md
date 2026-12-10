# FastMCP-BDI (`mcp-bdi/1.0` — `v0.2.0`)

**Symmetrische Sitzungsinitiative, Rückgabeverträge beim Aufruf und *Stateless* Zero-Redis-Multi-Peer-Routing für FastMCP 4.2+.**

!!! success "Neu in v0.2.0 — Zero-Redis-Architektur & Framework-Entkopplung"
    - ***Stateless* Sealed-JWE-Router (`RouteSealer` RFC 7516 `A256GCM`):** `BDIRouter(..., stateless_jwe=True)` verschlüsselt Ursprungsrouten direkt im Proxy-Grant-JWT — übersteht Kaltstarts und 50+ *Serverless*-Replikate **ohne Redis und ohne Datenbank**.
    - **`KeyValueGrantStore` (20+ Native Backends):** `KeyValueGrantStore.from_filetree("./.bdi_state")` bietet **100 % reine Python-Dateipersistenz** mit TTL sowie Firestore, DynamoDB, PostgreSQL, S3, Valkey, Vault, `SQLiteGrantStore` und `RedisGrantStore`.
    - **Deklarativer Event-Bus & Reine `BDIASGIMiddleware`:** Pub/Sub-Fan-Out (`bdi__subscribe`/`bdi__publish_event`) und framework-unabhängige ASGI-Sicherheit.

---

## Das Problem: Bidirektionale Nachrichten ≠ Symmetrische Initiative

Das **Model Context Protocol (MCP)** ermöglicht zwar bidirektionale JSON-RPC-2.0-Nachrichten *solange eine Verbindung geöffnet ist*, der Sitzungsaufbau ist jedoch strikt **einseitig**:

1. Nur der **Aufrufer (Client/Host)** kann eine Sitzung eröffnen (`initialize`).
2. Der **Aufgerufene (Server)** ist passiv: Sobald die HTTP-Anfrage endet oder ein Hintergrundprozess 45 Minuten dauert (AutoCAD-Grundrisserstellung, Bank-Batchlauf, tiefe Web-Recherche oder menschliche Freigabe), kann der MCP-Server nicht von selbst „aufwachen" und eine authentifizierte Rücksitzung zum Partner eröffnen.

!!! tip "Der Paradigmenwechsel von FastMCP-BDI"
    **FastMCP-BDI** löst die **Symmetrie der Sitzungsinitiative** direkt auf Basis von **FastMCP 4.2+**, ohne ein proprietäres Protokoll einzuführen. Jeder `FastMCPBDI`-Knoten fungiert gleichzeitig als MCP-Server (mit dynamischer OAuth/JWT-Scope-Prüfung) und als autonomer MCP-Client (der bei Abschluss eines Jobs eigenständig die Initiative übernimmt).

---

## Standard-MCP vs. Klassische Webhooks vs. FastMCP-BDI

| Funktion | Standard-MCP | Klassische REST-Webhooks | **FastMCP-BDI (`mcp-bdi/1.0`)** |
|---|:---:|:---:|:---:|
| Automatische Schema-Erkennung (`tools/list`) | ✅ | ❌ | ✅ **(Dynamisch per JWT-Scope gefiltert)** |
| Eigenständiger Rückruf nach Sitzungsende | ❌ | ✅ | ✅ |
| Keine fest codierten Callback-URLs | ❌ | ❌ *(statische Konfiguration)* | ✅ **(Kurzlebiger `InitiativeGrant`)** |
| Vorab-Validierung per JSON Schema | ❌ | ❌ *(manuell)* | ✅ **(`expected_output_schema`)** |
| Aufgabenbezogene OAuth/JWT-Scopes, TTL & Einmalnutzung | ❌ | ❌ *(statisches Geheimnis)* | ✅ **(Ed25519 / RS256 / HS256 / JWKS)** |
| Anti-Transitivitätsgrenze (`max_depth`) | ❌ | ❌ | ✅ **(Schutz vor *Confused Deputy*)** |
| Agnostischer Router mit NAT-Isolierung (`BDIRouter`) | ❌ | ❌ | ✅ **(Stateless JWE `A256GCM` — Kein Redis nötig!)** |
| Austauschbare Persistenz (`AsyncKeyValue` / `FileTree` / `Redis`) | ❌ | ❌ | ✅ **(100 % Python `FileTree` + 20+ Cloud-Stores)** |
| Framework-unabhängige reine ASGI-Middleware | ❌ | ❌ | ✅ **(`BDIASGIMiddleware` + SemVer `<5.0.0`)** |

---

## Ablauf der Symmetrischen Initiative

```mermaid
sequenceDiagram
    autonumber
    participant A as Knoten A (Omnichannel / Sprachagent)
    participant B as Knoten B (Billing-Worker / AutoCAD)

    Note over A: Erstellt InitiativeGrant (Ed25519 JWT)<br/>allowed_scopes=["on_job_ready"], TTL=30m
    A->>B: tools/call("enqueue_job", payload + grant)
    B-->>A: Sofortiges ACK {"status": "queued"} (Sitzung geschlossen!)

    Note over B: Langlaufende asynchrone Verarbeitung<br/>(Sekunden, Minuten oder Stunden...)

    Note over B: Prüft expected_output_schema<br/>und KEHRT DIE INITIATIVE UM!
    B->>A: Öffnet neue MCP-Sitzung (Bearer <grant_token>)
    Note over A: BDIScopeGuardMiddleware:<br/>1. Prüft JWT, TTL, aud & Widerruf<br/>2. Filtert tools/list auf allowed_scopes<br/>3. Verbraucht single_use-Grant atomar
    B->>A: tools/call("on_job_ready", validiertes_ergebnis)
    A-->>B: {"delivery_status": "ok"}
```

---

## Für KI-Agenten und 100 % Deterministische Systeme

Da `FastMCP-BDI` ausschließlich auf **JSON-Schema-Verträgen** und **OAuth/JWT-Grants** basiert, **ist ein LLM vollkommen optional**:

- **Deterministisch ↔ Deterministisch:** Ein Omnichannel-Chat-Gateway startet einen Abrechnungs-Batchjob und empfängt das fertige PDF asynchron ohne statisch hinterlegte Webhooks.
- **KI-Agent ↔ Deterministisch:** Ein Telefonie-Sprachagent stößt einen ERP-Job an und erhält während des Gesprächs eine Rückmeldung (oder initiiert einen Rückruf, falls das Telefonat innerhalb der TTL bereits beendet wurde).
- **KI-Agent ↔ KI-Agent:** Spezialisierte Agenten arbeiten über `BDIRouter` mit zentraler ACL-Governance und `correlation_id`-Audit-Trail zusammen.

---

## 🤖 Markdown-Blueprint für KI-Agenten (Überblick & Projekt-Bootstrap)

Kopieren Sie diesen Markdown-Block in Ihren KI-Coding-Agenten, um `FastMCP-BDI` in einem Projekt einzurichten:

````markdown
# KI-Aufgabe: FastMCP-BDI (`mcp-bdi/1.0`) einrichten
Vollständige LLM-Referenz: https://nexNation.github.io/FastMCP-BDI/llms-full.txt

- Installation: `uv add "fastmcp-bdi @ git+https://github.com/nexNation/FastMCP-BDI.git"`
- Passive MCP-Server oder eigene Webhook-Routen durch `FastMCPBDI(name, peer_id=..., public_uri=...)` ersetzen.
- `@peer.callback_tool` für Rückrufziele, `issue_grant()` beim Aufruf und `initiate_reverse_call()` nach Auftragsabschluss nutzen.
- `peer_id`, `/.well-known/mcp-bdi.json`-Endpunkte und JSON-Schema-Rückgabeverträge in `README.md` und `AGENTS.md` dokumentieren.
````
