<div align="center">

# ⚡ FastMCP-BDI

### **Bidirektionales Initiativprotokoll (`mcp-bdi/1.0`) für FastMCP 4.2+**

*Das fehlende Bindeglied zwischen dem **Model Context Protocol (MCP)** und der **Agent-to-Agent (A2A)**-Autonomie — verwandelt passive MCP-Server in symmetrische Knoten, die eigenständig Sitzungsinitiativen ergreifen können, abgesichert durch Rückgabeverträge beim Aufruf, Zero-Trust-OAuth/JWT-Scopes und domänenagnostisches Multi-Peer-Routing.*

<p>
  <strong>🌐 Sprache:</strong>
  <a href="./README.md">English</a> ·
  <a href="./README.pt-BR.md">Português (BR)</a> ·
  <a href="./README.es.md">Español</a> ·
  <b>Deutsch</b>
  &nbsp;|&nbsp;
  <strong>📖 Dokumentation:</strong>
  <a href="https://nexnation.github.io/FastMCP-BDI/">EN</a> ·
  <a href="https://nexnation.github.io/FastMCP-BDI/pt/">PT</a> ·
  <a href="https://nexnation.github.io/FastMCP-BDI/es/">ES</a> ·
  <a href="https://nexnation.github.io/FastMCP-BDI/de/">DE</a>
  &nbsp;|&nbsp;
  <strong>📂 Docs-Ordner:</strong>
  <a href="./docs/README.md">Index</a>
</p>

[![Release](https://img.shields.io/badge/release-v0.2.0-EC4899?style=for-the-badge)](https://github.com/nexNation/FastMCP-BDI/releases/tag/v0.2.0)
[![Protocol](https://img.shields.io/badge/protocol-mcp--bdi%2F1.0-7C3AED?style=for-the-badge)](./spec/RFC-0001-BDI-v1.md)
[![FastMCP](https://img.shields.io/badge/FastMCP-4.2%2B-0EA5E9?style=for-the-badge)](https://github.com/PrefectHQ/fastmcp)
[![Python](https://img.shields.io/badge/Python-3.11%2B-2563EB?style=for-the-badge&logo=python&logoColor=white)](./pyproject.toml)
[![Security](https://img.shields.io/badge/Zero--Trust-OAuth%20%2F%20Ed25519%20JWT-10B981?style=for-the-badge)](./docs/de/security.md)
[![License](https://img.shields.io/badge/License-Apache_2.0-F59E0B?style=for-the-badge)](./LICENSE)

</div>

---

## ✨ Neu in `v0.2.0` — Zero-Redis-Architektur & Framework-Entkopplung

- **🔐 *Stateless* Sealed-JWE-Router (`RouteSealer` — RFC 7516 `A256GCM`):** `BDIRouter(..., stateless_jwe=True)` verschlüsselt die Ursprungsroute direkt im Proxy-Grant-JWT (`bdi_jwe`) und übersteht Kaltstarts sowie 50+ *Serverless*-Replikate **ohne Redis und ohne Datenbank**.
- **🗄️ `KeyValueGrantStore` (20+ Native Backends über FastMCP `py-key-value-aio`):** Enthält **`KeyValueGrantStore.from_filetree("./.bdi_state")`** (100 % reine Python-Dateipersistenz mit TTL) sowie Firestore, DynamoDB, PostgreSQL, S3, Valkey, Vault, `SQLiteGrantStore` und `RedisGrantStore`.
- **📡 Deklarativer Event-Bus (`bdi__subscribe` / `bdi__publish_event`):** Multi-Subscriber-Fan-Out ohne statische REST-Webhooks.
- **🛡️ Reine `BDIASGIMiddleware`:** Framework-unabhängige ASGI-HTTP/JSON-RPC-Middleware (`fastmcp>=4.2.0,<5.0.0`).

---

## 🚀 Warum FastMCP-BDI?

Das klassische **MCP** unterstützt zwar bidirektionale JSON-RPC-2.0-*Nachrichten* innerhalb einer bestehenden Verbindung, unterliegt jedoch einer grundlegenden architektonischen Einschränkung: **Die Sitzungsinitiative ist strikt asymmetrisch**.

> Im reinen MCP „wacht" ein Server niemals von selbst auf, um eine Sitzung mit seinem Aufrufer zu starten. Wird die HTTP-Verbindung geschlossen oder dauert ein Auftrag 40 Minuten (AutoCAD-Grundrissberechnung, Bank-Batchlauf, tiefe Web-Recherche oder menschliche Freigabe), besitzt der aufgerufene Knoten keinen standardisierten, authentifizierten Mechanismus, um **selbst die Initiative zu übernehmen** und zurückzurufen.

**FastMCP-BDI** ermöglicht **Symmetrische Sitzungsinitiative**, ohne ein proprietäres Protokoll zu erfinden und ohne den FastMCP-Kern zu forken:

1. **Übergabe des Rückgabevertrags beim Aufruf (`InitiativeGrant`):** Beim Aufruf eines Dienstes oder Agenten übergibt der Konsument eine signierte **Reverse-Initiative-Berechtigung** mit Callback-Endpunkt, kurzlebigem OAuth/JWT-Token (TTL), strikter Tool-Allowlist und optionalem `expected_output_schema`.
2. **Vollständige Zeit- und Verbindungsentkopplung:** Der Zielknoten antwortet innerhalb von Millisekunden mit einem ACK und gibt die Verbindung frei. Sekunden oder Stunden später **kehren sich die Rollen um**: Der Zielknoten öffnet als authentifizierter MCP-Client eine neue Sitzung zum Aufrufer (oder Router) und erfüllt den Rückgabevertrag.
3. **100 % KI-agnostisch (Hybrider Deterministischer + Agentischer Bus):** Reine deterministische Systeme ohne LLM (**Omnichannel-Chat**, **ERP**, **Abrechnungs-Worker**) sprechen exakt dieselbe vertragliche Sprache wie ein **Telefonie-Sprachagent** oder ein **CAD-Ingenieursagent**. Keine fest codierten Webhook-URLs, keine doppelte Integrationsarchitektur.
4. **100 % Abwärtskompatibel (Graceful Degradation):** Jeder reguläre MCP-Client (Claude Desktop, Cursor, IDEs, offizielles SDK) verbindet sich nahtlos mit einem `FastMCPBDI`-Knoten.

---

## 📊 Standard-MCP vs. Klassische Webhooks vs. FastMCP-BDI

| Funktion | Standard-MCP | Klassische REST-Webhooks | **FastMCP-BDI (`mcp-bdi/1.0`)** |
|---|:---:|:---:|:---:|
| Automatische Schema-Erkennung (`tools/list`) | ✅ | ❌ | ✅ **(Dynamisch per Token gefiltert!)** |
| Eigenständige Initiative nach Sitzungsende | ❌ | ✅ | ✅ |
| Keine fest codierten Callback-URLs | ❌ | ❌ *(statische Registrierung)* | ✅ **(Kurzlebiger `InitiativeGrant`)** |
| Rückgabevertrag per JSON Schema validiert | ❌ | ❌ *(manuell)* | ✅ **(`expected_output_schema`)** |
| Aufgabenbezogene OAuth/JWT-Scopes, TTL & Einmalnutzung | ❌ | ❌ *(statisches Geheimnis)* | ✅ **(Ed25519 / RS256 / HS256 / JWKS)** |
| Anti-Transitivitätskontrolle (`max_depth`) | ❌ | ❌ | ✅ **(Schutz vor *Confused Deputy*)** |
| Zentraler Router mit NAT-Isolierung (`BDIRouter`) | ❌ | ❌ | ✅ **(Stateless JWE `A256GCM` — Kein Redis erforderlich!)** |
| Deklarativer Pub/Sub-Event-Bus (`bdi__subscribe`) | ❌ | ❌ *(Punkt-zu-Punkt)* | ✅ **(Multi-Subscriber-Fan-Out + Filter)** |
| Austauschbare Persistenz (`AsyncKeyValue` / `FileTree` / `Redis`) | ❌ | ❌ | ✅ **(20+ Backends via FastMCP `py-key-value-aio`)** |
| Framework-unabhängige reine ASGI-Middleware | ❌ | ❌ | ✅ **(`BDIASGIMiddleware` + SemVer `<5.0.0`)** |

---

## 🏗️ Architektur

```mermaid
sequenceDiagram
    autonumber
    participant A as Knoten A (Omnichannel / Sprachagent)
    participant B as Knoten B (Billing-Worker / AutoCAD)

    Note over A: Erstellt InitiativeGrant (Ed25519 JWT)<br/>allowed_scopes=["on_job_ready"], TTL=30m
    A->>B: tools/call("enqueue_job", payload + grant)
    B-->>A: Sofortiges ACK {"status": "queued"} (Verbindung geschlossen!)

    Note over B: Asynchrone Langzeitverarbeitung<br/>(Sekunden, Minuten oder Stunden...)

    Note over B: Validiert expected_output_schema lokal<br/>und KEHRT DIE INITIATIVE UM!
    B->>A: Öffnet neue MCP-Sitzung (Bearer <grant_token>)
    Note over A: BDIScopeGuardMiddleware:<br/>1. Prüft JWT, TTL, aud & Widerruf<br/>2. Verbirgt interne Tools in tools/list<br/>3. Verbraucht single_use-Grant atomar
    B->>A: tools/call("on_job_ready", validiertes_ergebnis)
    A-->>B: {"delivery_status": "ok"}
```

---

## ⚡ Schnellstart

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
        print(f"✅ Rechnung für {ticket_id} zugestellt: {pdf_url}")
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
        print("Antwort:", ack)

asyncio.run(demo())
```

---

## 🛡️ Zero-Trust-Sicherheit (Anti-*Confused Deputy*)

- **Offene Erkennung & Asymmetrisches JWKS:** Jeder Knoten stellt `GET /.well-known/mcp-bdi.json` sowie `GET /.well-known/jwks.json` (`Ed25519` / `RSA`) bereit.
- **Dynamisches Least-Privilege (`tools/list`):** Ein mit `InitiativeGrant` authentifizierter Partner sieht **ausschließlich** die in `allowed_scopes` freigegebenen Tools.
- **Atomarer `single_use`-Schutz:** Verhindert Replay-Angriffe sowohl im Speicher als auch in Redis (`SET NX EX`).
- **Anti-Transitivität (`max_depth`):** Standardmäßig `max_depth=0` — verhindert unbefugte Weitergabe einer Berechtigung an Dritte.

---

## 🤖 Markdown-Blueprint für KI-Agenten (Installation, Implementierung & Dokumentation)

Dieses Repository enthält [`AGENTS.md`](./AGENTS.md), [`skills/fastmcp-bdi/SKILL.md`](./skills/fastmcp-bdi/SKILL.md), [`llms.txt`](./llms.txt) und [`llms-full.txt`](./llms-full.txt). Kopieren Sie den folgenden Markdown-Block direkt in Ihren KI-Coding-Agenten (Antigravity, Claude Code, Cursor, Copilot, Codex):

````markdown
# KI-Agenten-Anweisungen — FastMCP-BDI v0.2.0 (`mcp-bdi/1.0`)
Vollständiger Kontext: https://nexNation.github.io/FastMCP-BDI/llms-full.txt | Regeln: AGENTS.md

1. INSTALLATION:
   - Zero-Infra-Standard (inkl. JWE Sealer + 100% Python FileTreeStore):
     `uv add "fastmcp-bdi @ git+https://github.com/nexNation/FastMCP-BDI.git"`
   - Optionales Redis-Extra: `uv add "fastmcp-bdi[redis] @ git+https://github.com/nexNation/FastMCP-BDI.git"`
   - Optionaler Agent-Skill: `skills/fastmcp-bdi/SKILL.md` nach `~/.agents/skills/fastmcp-bdi/SKILL.md` kopieren.

2. IMPLEMENTIERUNG:
   - `FastMCPBDI(name, peer_id=..., public_uri=...)` verwenden (keine eigenen REST-Webhooks bauen).
   - Callback-Zieltools mit `@peer.callback_tool` dekorieren.
   - Grants beim Aufruf über `await caller.issue_grant(allowed_scopes=[...], ttl_seconds=..., single_use=True, expected_output_schema={...})` ausstellen.
   - Grant im Worker speichern (`await worker.register_inbound_grant(grant)`) und Initiative asynchron umkehren (`await worker.initiate_reverse_call(grant_id, tool_name, payload)`).
   - Für Multi-Peer-/NAT-Topologien `BDIRouter(..., stateless_jwe=True, sealing_secret="...")` + `ACLRoutePolicy` (kein Redis erforderlich!) und optional `KeyValueGrantStore.from_filetree("./.bdi_state")` nutzen.
   - Für reine Starlette/FastAPI/MCP-SDK-Apps `BDIASGIMiddleware` verwenden.
   - In-Memory über Streamable HTTP mit `VirtualBDIMesh` (`fastmcp_bdi.testing`) testen.

3. DOKUMENTATION:
   - `peer_id`, `/.well-known/mcp-bdi.json`, `@peer.callback_tool`-Verträge, `expected_output_schema` und `ACLRoutePolicy` dokumentieren.
   - Alle 4 Sprachen (EN, PT-BR, ES, DE) synchron halten und mit `uv run pytest -v && uv run mkdocs build --strict` prüfen.
````

---

## 📜 Dokumentation & Lizenz

- **Vollständige Dokumentation (EN / PT / ES / DE):** [https://nexNation.github.io/FastMCP-BDI/de/](https://nexNation.github.io/FastMCP-BDI/de/)
- **Offene Protokollspezifikation:** [spec/RFC-0001-BDI-v1.md](./spec/RFC-0001-BDI-v1.md)
- **Lizenz:** [Apache 2.0](./LICENSE) — Copyright © 2026 nexNation
