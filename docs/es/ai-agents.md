# Guía para Agentes de IA (`AGENTS.md`, `SKILL.md` y `llms.txt`)

`FastMCP-BDI` está diseñado **AI-first**: todas las capas del repositorio y del sitio de documentación incluyen bloques Markdown estructurados para que los agentes de programación (**Antigravity**, **Claude Code**, **Cursor**, **GitHub Copilot**, **Codex**, **Windsurf**) puedan **instalar, implementar, probar y documentar** sistemas BDI sin suposiciones.

---

## 1. Puntos de Entrada Legibles por IAs

| Artefacto | Ubicación / URL | Propósito |
|---|---|---|
| **`AGENTS.md`** | [`AGENTS.md`](https://github.com/nexNation/FastMCP-BDI/blob/main/AGENTS.md) | Reglas de ingeniería, patrones arquitectónicos, invariantes de seguridad y sincronización en 4 idiomas. |
| **`SKILL.md`** | [`skills/fastmcp-bdi/SKILL.md`](https://github.com/nexNation/FastMCP-BDI/blob/main/skills/fastmcp-bdi/SKILL.md) | Skill lista para instalar en agentes compatibles con recetas completas de `FastMCPBDI` y `BDIRouter`. |
| **`llms.txt`** | [`https://nexNation.github.io/FastMCP-BDI/llms.txt`](https://nexNation.github.io/FastMCP-BDI/llms.txt) | Índice estándar `llms.txt` para lectura automática de documentación vía URL. |
| **`llms-full.txt`** | [`https://nexNation.github.io/FastMCP-BDI/llms-full.txt`](https://nexNation.github.io/FastMCP-BDI/llms-full.txt) | Referencia técnica consolidada en un solo archivo (API completa, esquemas, códigos de error y plantillas). |
| **Hooks de IDE** | `CLAUDE.md`, `.github/copilot-instructions.md` | Inyección automática de contexto para Claude Code y GitHub Copilot. |

### Instalación de la Skill Oficial

```bash
mkdir -p ~/.agents/skills/fastmcp-bdi
curl -fsSL https://raw.githubusercontent.com/nexNation/FastMCP-BDI/main/skills/fastmcp-bdi/SKILL.md \
  -o ~/.agents/skills/fastmcp-bdi/SKILL.md
```

---

## 2. Prompts en Markdown Listos para Copiar y Pegar en tu IA

### A. Prompt: Instalar e Implementar Nodos BDI Punto a Punto

````markdown
Vas a implementar Iniciativa Bidireccional asíncrona sobre MCP usando `fastmcp-bdi` (`mcp-bdi/1.0` sobre FastMCP 4.2+).
Lee primero `https://nexNation.github.io/FastMCP-BDI/llms-full.txt` (o `AGENTS.md`) y ejecuta:

1. Instala el paquete con uv:
   `uv add "fastmcp-bdi @ git+https://github.com/nexNation/FastMCP-BDI.git"`
2. Implementa el Emisor y el Worker usando `FastMCPBDI(name, peer_id=..., public_uri=...)`:
   - Nunca crees rutas REST de webhook improvisadas; usa `@caller.callback_tool` para recibir retornos inversos.
   - Emite la concesión en el consumo con `await caller.issue_grant(allowed_scopes=[...], subject_peer_id=..., ttl_seconds=..., single_use=True, expected_output_schema={...})`.
   - Registra el grant en el worker con `await worker.register_inbound_grant(grant)` y dispara la iniciativa inversa con `await worker.initiate_reverse_call(grant_id, target_tool, payload)`.
3. Escribe pruebas de integración con `from fastmcp_bdi.testing import VirtualBDIMesh` (sin puertos TCP) y ejecuta `uv run pytest -v`.
````

### B. Prompt: Implementar Malla Multinodo Cero-Redis con `BDIRouter` Stateless JWE (`v0.2.0`)

````markdown
Implementa un Session Broker Hub-and-Spoke MCP-BDI usando `BDIRouter(..., stateless_jwe=True)`, `ACLRoutePolicy` y `KeyValueGrantStore` de `fastmcp_bdi` (v0.2.0+):

1. Instala sin necesidad de Redis:
   `uv add "fastmcp-bdi @ git+https://github.com/nexNation/FastMCP-BDI.git"`
2. Configura `BDIRouter(..., stateless_jwe=True, sealing_secret="...")` con `KeyValueGrantStore.from_filetree("./.bdi_state")` (100% Python puro — o cualquiera de los 20+ backends `AsyncKeyValue`) y `ACLRoutePolicy`.
3. Registra los nodos con `await router.register_peer(peer_id=..., mcp_endpoint=..., capabilities=[...])`.
4. Delega sin bloquear con `await router.delegate(..., async_dispatch=True)` emitiendo un Sealed JWE Proxy Grant (`A256GCM`) apuntando solo al Router.
5. Asegura que los workers invoquen `target_tool="bdi__router_callback"` o usen `bdi__subscribe` / `bdi__publish_event`.
6. Prueba de extremo a extremo con `VirtualBDIMesh`.
````

### C. Prompt: Documentar y Sincronizar los 4 Idiomas (`EN`, `PT`, `ES`, `DE`)

````markdown
Actualiza la documentación de `FastMCP-BDI` siguiendo el contrato de documentación para IAs:

1. Mantén sincronizados `spec/RFC-0001-BDI-v1.md`, `spec/schemas/*.schema.json`, `llms.txt` y `llms-full.txt`.
2. Mantén paridad completa en los 4 idiomas:
   - READMEs raíz: `README.md` (EN), `README.pt-BR.md` (PT), `README.es.md` (ES), `README.de.md` (DE)
   - Sitio MkDocs: `docs/en/`, `docs/pt/`, `docs/es/`, `docs/de/`
3. Incluye un bloque Markdown de guía para IAs en cada página.
4. Valida antes del commit:
   `uv run ruff check src tests examples && uv run pytest -v && uv run mkdocs build --strict`
````
