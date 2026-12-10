# Guia para Agentes de IA (`AGENTS.md`, `SKILL.md` e `llms.txt`)

O `FastMCP-BDI` foi projetado **AI-first**: todas as camadas do repositório e do site de documentação trazem blocos Markdown estruturados para que agentes de código (**Antigravity**, **Claude Code**, **Cursor**, **GitHub Copilot**, **Codex**, **Windsurf**) consigam **instalar, implementar, testar e documentar** sistemas BDI sem adivinhações.

---

## 1. Pontos de Entrada Legíveis por IAs

| Artefato | Localização / URL | Finalidade |
|---|---|---|
| **`AGENTS.md`** | [`AGENTS.md`](https://github.com/nexNation/FastMCP-BDI/blob/main/AGENTS.md) | Regras carregadas automaticamente por agentes: padrões de código, invariantes de segurança e paridade em 4 idiomas. |
| **`SKILL.md`** | [`skills/fastmcp-bdi/SKILL.md`](https://github.com/nexNation/FastMCP-BDI/blob/main/skills/fastmcp-bdi/SKILL.md) | Skill pronta para instalar em agentes compatíveis ensinando `FastMCPBDI` e `BDIRouter`. |
| **`llms.txt`** | [`https://nexNation.github.io/FastMCP-BDI/llms.txt`](https://nexNation.github.io/FastMCP-BDI/llms.txt) | Índice padrão `llms.txt` para leitura automática da documentação via URL. |
| **`llms-full.txt`** | [`https://nexNation.github.io/FastMCP-BDI/llms-full.txt`](https://nexNation.github.io/FastMCP-BDI/llms-full.txt) | Contexto técnico consolidado em arquivo único (API completa, schemas, códigos de erro e receitas). |
| **Hooks de IDE** | `CLAUDE.md`, `.github/copilot-instructions.md` | Injeção automática de contexto para Claude Code e GitHub Copilot. |

### Instalando a Skill Oficial na sua IA

```bash
mkdir -p ~/.agents/skills/fastmcp-bdi
curl -fsSL https://raw.githubusercontent.com/nexNation/FastMCP-BDI/main/skills/fastmcp-bdi/SKILL.md \
  -o ~/.agents/skills/fastmcp-bdi/SKILL.md
```

---

## 2. Prompts em Markdown Prontos para Copiar e Colar na sua IA

### A. Prompt: Instalar e Implementar Dois Nós BDI Ponto-a-Ponto

````markdown
Você vai implementar Iniciativa Bidirecional assíncrona sobre MCP usando `fastmcp-bdi` (`mcp-bdi/1.0` sobre FastMCP 4.2+).
Leia primeiro `https://nexNation.github.io/FastMCP-BDI/llms-full.txt` (ou `AGENTS.md`) e execute:

1. Instale via uv:
   `uv add "fastmcp-bdi @ git+https://github.com/nexNation/FastMCP-BDI.git"`
2. Implemente o Chamador e o Worker usando `FastMCPBDI(name, peer_id=..., public_uri=...)`:
   - Nunca crie rotas REST de webhook improvisadas; use `@caller.callback_tool` para receber retornos reversos.
   - Emita a concessão no consumo com `await caller.issue_grant(allowed_scopes=[...], subject_peer_id=..., ttl_seconds=..., single_use=True, expected_output_schema={...})`.
   - Registre o grant no worker via `await worker.register_inbound_grant(grant)` e dispare a iniciativa reversa em background com `await worker.initiate_reverse_call(grant_id, target_tool, payload)`.
3. Escreva testes de integração usando `from fastmcp_bdi.testing import VirtualBDIMesh` (sem abrir portas TCP) e valide com `uv run pytest -v`.
````

### B. Prompt: Implementar Malha Multi-Nó Zero-Redis com `BDIRouter` Stateless JWE (`v0.2.0`)

````markdown
Implemente um Session Broker Hub-and-Spoke MCP-BDI usando `BDIRouter(..., stateless_jwe=True)`, `ACLRoutePolicy` e `KeyValueGrantStore` do pacote `fastmcp_bdi` (v0.2.0+):

1. Instale (zero servidor Redis obrigatório):
   `uv add "fastmcp-bdi @ git+https://github.com/nexNation/FastMCP-BDI.git"`
2. Configure `BDIRouter(..., stateless_jwe=True, sealing_secret="...")` com `KeyValueGrantStore.from_filetree("./.bdi_state")` (100% Python puro — ou qualquer um dos 20+ stores `AsyncKeyValue` do FastMCP) e `ACLRoutePolicy`.
3. Registre os nós com `await router.register_peer(peer_id=..., mcp_endpoint=..., capabilities=[...])`.
4. Delegue tarefas sem bloquear usando `await router.delegate(..., async_dispatch=True)` devolvendo `task_id` imediato ao chamador enquanto o worker recebe um Sealed JWE Proxy Grant (`A256GCM`) apontando apenas para o Roteador.
5. Garanta que os workers acionem `target_tool="bdi__router_callback"` em `initiate_reverse_call(...)` ou usem `bdi__subscribe` / `bdi__publish_event` para fan-out declarativo.
6. Teste ponta a ponta com `VirtualBDIMesh` (incluindo failover stateless após restart).
````

### C. Prompt: Documentar e Sincronizar os 4 Idiomas (`EN`, `PT`, `ES`, `DE`)

````markdown
Atualize a documentação do `FastMCP-BDI` seguindo o contrato de documentação para IAs do repositório:

1. Mantenha `spec/RFC-0001-BDI-v1.md`, `spec/schemas/*.schema.json`, `llms.txt` e `llms-full.txt` sincronizados com qualquer alteração de código ou protocolo.
2. Mantenha 100% de paridade estrutural e de exemplos nos 4 idiomas:
   - READMEs raiz: `README.md` (EN), `README.pt-BR.md` (PT), `README.es.md` (ES), `README.de.md` (DE)
   - Site MkDocs: `docs/en/`, `docs/pt/`, `docs/es/`, `docs/de/`
3. Inclua em cada página um bloco Markdown de orientação para IAs para que outros agentes executem o padrão documentado diretamente.
4. Valide antes do commit:
   `uv run ruff check src tests examples && uv run pytest -v && uv run mkdocs build --strict`
````
