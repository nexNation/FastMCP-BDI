# AI Agents Guide (`AGENTS.md`, `SKILL.md` & `llms.txt`)

`FastMCP-BDI` is designed **AI-first**: every layer of the repository and documentation site includes machine-readable Markdown blueprints so coding agents (**Antigravity**, **Claude Code**, **Cursor**, **GitHub Copilot**, **Codex**, **Windsurf**) can **install, implement, test, and document** BDI systems with zero guesswork.

---

## 1. Machine-Readable Entrypoints for AI Agents

| Artifact | Location / URL | Purpose |
|---|---|---|
| **`AGENTS.md`** | [`AGENTS.md`](https://github.com/nexNation/FastMCP-BDI/blob/main/AGENTS.md) | Auto-loaded engineering rules, architectural patterns, security invariants, and 4-language doc sync rules. |
| **`SKILL.md`** | [`skills/fastmcp-bdi/SKILL.md`](https://github.com/nexNation/FastMCP-BDI/blob/main/skills/fastmcp-bdi/SKILL.md) | Drop-in Agent Skill teaching any compatible AI agent how to build `FastMCPBDI` peers and `BDIRouter` meshes. |
| **`llms.txt`** | [`https://nexNation.github.io/FastMCP-BDI/llms.txt`](https://nexNation.github.io/FastMCP-BDI/llms.txt) | Standard LLM documentation index for web-fetching agents. |
| **`llms-full.txt`** | [`https://nexNation.github.io/FastMCP-BDI/llms-full.txt`](https://nexNation.github.io/FastMCP-BDI/llms-full.txt) | Single-file consolidated API reference, schemas, error codes, and copy-paste blueprints. |
| **IDE Hooks** | `CLAUDE.md`, `.github/copilot-instructions.md` | Automatic context injection for Claude Code and GitHub Copilot. |

### Installing the Bundled Agent Skill

```bash
mkdir -p ~/.agents/skills/fastmcp-bdi
curl -fsSL https://raw.githubusercontent.com/nexNation/FastMCP-BDI/main/skills/fastmcp-bdi/SKILL.md \
  -o ~/.agents/skills/fastmcp-bdi/SKILL.md
```

---

## 2. Copy-Paste Markdown Prompts for AI Agents

### A. Prompt: Install & Scaffold a Peer-to-Peer BDI System

````markdown
You are implementing asynchronous Bidirectional Initiative over MCP using `fastmcp-bdi` (`mcp-bdi/1.0` on top of FastMCP 4.2+).
Read `https://nexNation.github.io/FastMCP-BDI/llms-full.txt` (or `AGENTS.md`) first, then:

1. Install the package via uv:
   `uv add "fastmcp-bdi @ git+https://github.com/nexNation/FastMCP-BDI.git"`
2. Implement the Caller and Worker using `FastMCPBDI(name, peer_id=..., public_uri=...)`:
   - Never create ad-hoc REST webhook routes; use `@caller.callback_tool` for reverse callbacks.
   - Mint a consumption-time grant via `await caller.issue_grant(allowed_scopes=[...], subject_peer_id=..., ttl_seconds=..., single_use=True, expected_output_schema={...})`.
   - Register the grant on the worker with `await worker.register_inbound_grant(grant)` and trigger reverse initiative asynchronously via `await worker.initiate_reverse_call(grant_id, target_tool, payload)`.
3. Write integration tests using `from fastmcp_bdi.testing import VirtualBDIMesh` (zero TCP ports) and run `uv run pytest -v`.
````

### B. Prompt: Implement a Zero-Redis Stateless JWE `BDIRouter` Mesh (`v0.2.0`)

````markdown
Implement a Hub-and-Spoke MCP-BDI Session Broker using `BDIRouter(..., stateless_jwe=True)`, `ACLRoutePolicy`, and `KeyValueGrantStore` from `fastmcp_bdi` (v0.2.0+):

1. Install (zero external Redis required):
   `uv add "fastmcp-bdi @ git+https://github.com/nexNation/FastMCP-BDI.git"`
2. Configure `BDIRouter(..., stateless_jwe=True, sealing_secret="...")` with `KeyValueGrantStore.from_filetree("./.bdi_state")` (100% pure Python — or any of FastMCP's 20+ `AsyncKeyValue` cloud stores) and `ACLRoutePolicy`.
3. Register peers with `await router.register_peer(peer_id=..., mcp_endpoint=..., capabilities=[...])`.
4. Delegate tasks non-blockingly via `await router.delegate(..., async_dispatch=True)` so low-latency callers immediately receive a `task_id` while workers receive an isolated Sealed JWE Proxy Grant (`A256GCM`) pointing only to the Router.
5. Ensure workers invoke `target_tool="bdi__router_callback"` on `initiate_reverse_call(...)`, or use `bdi__subscribe` / `bdi__publish_event` for multi-subscriber fan-out.
6. Test end-to-end with `VirtualBDIMesh` (including cold-restart stateless JWE failover).
````

### C. Prompt: Document & Synchronize Across All 4 Languages (`EN`, `PT`, `ES`, `DE`)

````markdown
Update the `FastMCP-BDI` documentation following the repository's AI documentation contract:

1. Keep `spec/RFC-0001-BDI-v1.md`, `spec/schemas/*.schema.json`, `llms.txt`, and `llms-full.txt` synchronized with any code or protocol change.
2. Maintain 100% structural and code-example parity across all 4 languages:
   - Root READMEs: `README.md` (EN), `README.pt-BR.md` (PT), `README.es.md` (ES), `README.de.md` (DE)
   - Docs site: `docs/en/`, `docs/pt/`, `docs/es/`, `docs/de/`
3. Include an AI Markdown guidance block on every documentation page so downstream LLMs can execute the documented pattern directly.
4. Validate before committing:
   `uv run ruff check src tests examples && uv run pytest -v && uv run mkdocs build --strict`
````
