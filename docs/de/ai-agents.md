# KI-Agenten-Leitfaden (`AGENTS.md`, `SKILL.md` & `llms.txt`)

`FastMCP-BDI` ist konsequent **AI-first** aufgebaut: Jede Ebene des Repositories und der Dokumentationsseite enthält maschinenlesbare Markdown-Blueprints, damit Coding-Agenten (**Antigravity**, **Claude Code**, **Cursor**, **GitHub Copilot**, **Codex**, **Windsurf**) BDI-Systeme fehlerfrei **installieren, implementieren, testen und dokumentieren** können.

---

## 1. Maschinenlesbare Einstiegspunkte für KI-Agenten

| Artefakt | Pfad / URL | Zweck |
|---|---|---|
| **`AGENTS.md`** | [`AGENTS.md`](https://github.com/nexNation/FastMCP-BDI/blob/main/AGENTS.md) | Automatisch geladene Architekturregeln, Sicherheitsinvarianten und 4-Sprachen-Dokumentationsregeln. |
| **`SKILL.md`** | [`skills/fastmcp-bdi/SKILL.md`](https://github.com/nexNation/FastMCP-BDI/blob/main/skills/fastmcp-bdi/SKILL.md) | Direkt installierbarer Agent-Skill für `FastMCPBDI`-Knoten und `BDIRouter`-Netze. |
| **`llms.txt`** | [`https://nexNation.github.io/FastMCP-BDI/llms.txt`](https://nexNation.github.io/FastMCP-BDI/llms.txt) | Standardisierter `llms.txt`-Index für Web-lesende KI-Agenten. |
| **`llms-full.txt`** | [`https://nexNation.github.io/FastMCP-BDI/llms-full.txt`](https://nexNation.github.io/FastMCP-BDI/llms-full.txt) | Konsolidierte Einzeldatei mit kompletter API-Referenz, Schemas, Fehlercodes und Vorlagen. |
| **IDE-Hooks** | `CLAUDE.md`, `.github/copilot-instructions.md` | Automatische Kontextinjektion für Claude Code und GitHub Copilot. |

### Offiziellen Agent-Skill installieren

```bash
mkdir -p ~/.agents/skills/fastmcp-bdi
curl -fsSL https://raw.githubusercontent.com/nexNation/FastMCP-BDI/main/skills/fastmcp-bdi/SKILL.md \
  -o ~/.agents/skills/fastmcp-bdi/SKILL.md
```

---

## 2. Copy-Paste-Markdown-Prompts für KI-Agenten

### A. Prompt: Peer-to-Peer-BDI-Knoten installieren & implementieren

````markdown
Implementiere asynchrone Bidirektionale Initiative über MCP mit `fastmcp-bdi` (`mcp-bdi/1.0` auf FastMCP 4.2+).
Lies zuerst `https://nexNation.github.io/FastMCP-BDI/llms-full.txt` (oder `AGENTS.md`) und führe aus:

1. Paket per uv installieren:
   `uv add "fastmcp-bdi @ git+https://github.com/nexNation/FastMCP-BDI.git"`
2. Aufrufer und Worker mit `FastMCPBDI(name, peer_id=..., public_uri=...)` implementieren:
   - Keine eigenen REST-Webhook-Routen bauen; `@caller.callback_tool` für Rückrufe verwenden.
   - Grant beim Aufruf via `await caller.issue_grant(allowed_scopes=[...], subject_peer_id=..., ttl_seconds=..., single_use=True, expected_output_schema={...})` erzeugen.
   - Grant am Worker mit `await worker.register_inbound_grant(grant)` registrieren und Rücksitzung asynchron über `await worker.initiate_reverse_call(grant_id, target_tool, payload)` starten.
3. Integrationstests mit `from fastmcp_bdi.testing import VirtualBDIMesh` (ohne TCP-Ports) schreiben und `uv run pytest -v` ausführen.
````

### B. Prompt: Multi-Peer-`BDIRouter` mit Redis implementieren

````markdown
Implementiere einen Hub-and-Spoke-MCP-BDI-Session-Broker mit `BDIRouter`, `ACLRoutePolicy` und `RedisGrantStore` aus `fastmcp_bdi`:

1. Mit Redis-Unterstützung installieren:
   `uv add "fastmcp-bdi[redis] @ git+https://github.com/nexNation/FastMCP-BDI.git"`
2. `ACLRoutePolicy` nach Least-Privilege-Prinzip konfigurieren (`caller_peer_id -> target_peer_id -> allowed_tools`).
3. Knoten über `await router.register_peer(peer_id=..., mcp_endpoint=..., capabilities=[...])` registrieren.
4. Nicht-blockierend via `await router.delegate(..., async_dispatch=True)` delegieren, sodass Aufrufer sofort eine `task_id` erhalten und Worker nur einen isolierten Proxy Grant mit Router-URL sehen.
5. Worker rufen bei `initiate_reverse_call(...)` stets `target_tool="bdi__router_callback"` auf.
6. End-to-End mit `VirtualBDIMesh` + `fakeredis.aioredis.FakeRedis(decode_responses=True)` testen.
````

### C. Prompt: Dokumentation in allen 4 Sprachen (`EN`, `PT`, `ES`, `DE`) synchron halten

````markdown
Aktualisiere die `FastMCP-BDI`-Dokumentation gemäß dem KI-Dokumentationsvertrag:

1. Halte `spec/RFC-0001-BDI-v1.md`, `spec/schemas/*.schema.json`, `llms.txt` und `llms-full.txt` synchron.
2. Wahre vollständige Parität über alle 4 Sprachen:
   - Root-READMEs: `README.md` (EN), `README.pt-BR.md` (PT), `README.es.md` (ES), `README.de.md` (DE)
   - MkDocs-Seite: `docs/en/`, `docs/pt/`, `docs/es/`, `docs/de/`
3. Füge auf jeder Seite einen Markdown-Anleitungsblock für KI-Agenten ein.
4. Vor dem Commit prüfen:
   `uv run ruff check src tests examples && uv run pytest -v && uv run mkdocs build --strict`
````
