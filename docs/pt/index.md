# FastMCP-BDI (`mcp-bdi/1.0` — `v0.2.0`)

**Iniciativa Simétrica de Sessão, Contratos de Retorno no Consumo e Roteamento Multi-Nó *Stateless* Zero-Redis para FastMCP 4.2+.**

!!! success "Novidades da v0.2.0 — Arquitetura Zero-Redis e Desacoplamento"
    - **Roteador *Stateless* Sealed JWE (`RouteSealer` RFC 7516 `A256GCM`):** `BDIRouter(..., stateless_jwe=True)` criptografa a rota original dentro do próprio JWT do Proxy Grant — sobrevivendo a *restarts* e 50+ réplicas *serverless* **sem exigir Redis nem banco de dados**.
    - **`KeyValueGrantStore` (20+ Backends Nativos):** `KeyValueGrantStore.from_filetree("./.bdi_state")` traz **persistência em disco 100% Python puro** com TTL nativo, além de Firestore, DynamoDB, PostgreSQL, S3, Valkey, Vault, `SQLiteGrantStore` e `RedisGrantStore`.
    - **Barramento Declarativo de Eventos & `BDIASGIMiddleware` Puro:** Fan-out pub/sub (`bdi__subscribe`/`bdi__publish_event`) e guarda ASGI JSON-RPC independente de framework.

---

## O Problema: Mensagens Bidirecionais ≠ Simetria de Iniciativa

O **Model Context Protocol (MCP)** oferece mensagens JSON-RPC 2.0 bidirecionais *enquanto uma conexão permanece aberta*, mas o estabelecimento da sessão é estritamente **unilateral**:

1. Apenas o **Chamador (Cliente/Host)** pode abrir uma sessão (`initialize`).
2. O **Chamado (Servidor)** é passivo: assim que a requisição HTTP termina ou quando um processamento em background leva 45 minutos (gerar planta no AutoCAD, processar lote bancário, pesquisa web profunda ou aprovação humana), o servidor MCP não possui meio nativo, padronizado e autenticado de "acordar" e iniciar uma nova sessão MCP de volta.

!!! tip "A Mudança de Paradigma do FastMCP-BDI"
    O **FastMCP-BDI** resolve a **Simetria de Iniciativa de Sessão** sobre o **FastMCP 4.2+** oficial sem inventar um formato proprietário incompatível. Todo nó `FastMCPBDI` atua simultaneamente como Servidor MCP (impondo escopos dinâmicos OAuth/JWT) e como Cliente MCP autônomo (invertendo a iniciativa sempre que um job ou evento é concluído).

---

## MCP Padrão vs. Webhooks Tradicionais vs. FastMCP-BDI

| Capacidade | MCP Padrão | Webhooks REST Tradicionais | **FastMCP-BDI (`mcp-bdi/1.0`)** |
|---|:---:|:---:|:---:|
| Descoberta automática de schemas (`tools/list`) | ✅ | ❌ | ✅ **(Filtrada dinamicamente pelo escopo JWT)** |
| Retorno autônomo após fechamento da sessão | ❌ | ✅ | ✅ |
| Zero URLs chumbadas no código | ❌ | ❌ *(configuração estática)* | ✅ **(`InitiativeGrant` efêmero)** |
| Validação prévia do contrato de retorno | ❌ | ❌ *(manual)* | ✅ **(`expected_output_schema`)** |
| Escopo OAuth/JWT com TTL e uso único | ❌ | ❌ *(segredo fixo)* | ✅ **(Ed25519 / RS256 / HS256 / JWKS)** |
| Limite anti-transitividade (`max_depth`) | ❌ | ❌ | ✅ **(Previne *Confused Deputy*)** |
| Roteador agnóstico com isolamento NAT (`BDIRouter`) | ❌ | ❌ | ✅ **(Stateless JWE `A256GCM` — Zero Redis obrigatório!)** |
| Persistência Plugável (`AsyncKeyValue` / `FileTree` / `Redis`) | ❌ | ❌ | ✅ **(`FileTree` 100% Python + 20+ Cloud Stores)** |
| Guarda ASGI pura independente de framework | ❌ | ❌ | ✅ **(`BDIASGIMiddleware` + SemVer `<5.0.0`)** |

---

## Fluxo de Iniciativa Simétrica

```mermaid
sequenceDiagram
    autonumber
    participant A as Nó A (Omnichannel / Agente de Voz)
    participant B as Nó B (Worker Faturamento / AutoCAD)

    Note over A: Emite InitiativeGrant (JWT Ed25519)<br/>allowed_scopes=["on_job_ready"], TTL=30m
    A->>B: tools/call("enqueue_job", payload + grant)
    B-->>A: ACK imediato {"status": "queued"} (Sessão encerrada!)

    Note over B: Processamento assíncrono longo<br/>(segundos, minutos ou horas...)

    Note over B: Valida expected_output_schema<br/>e INVERTE A INICIATIVA!
    B->>A: Abre nova sessão MCP (Bearer <grant_token>)
    Note over A: BDIScopeGuardMiddleware:<br/>1. Verifica JWT, TTL, aud e revogação<br/>2. Filtra tools/list para allowed_scopes<br/>3. Consome grant se single_use=True
    B->>A: tools/call("on_job_ready", payload_validado)
    A-->>B: {"delivery_status": "ok"}
```

---

## Feito para Agentes de IA e Sistemas 100% Determinísticos

Como o `FastMCP-BDI` baseia-se puramente em **contratos JSON Schema** e **concessões OAuth/JWT**, **a presença de um LLM é totalmente opcional**:

- **Determinístico ↔ Determinístico:** Um Gateway de Chat Omnichannel dispara um lote de boletos e recebe o PDF pronto de forma assíncrona sem nenhum webhook estático cadastrado.
- **Agente de IA ↔ Determinístico:** Um Agente de Voz em Telefonia aciona um worker de ERP e recebe um aviso no meio da ligação (ou dispara uma chamada ativa de retorno caso a ligação original tenha encerrado dentro do TTL).
- **Agente de IA ↔ Agente de IA:** Múltiplos agentes especialistas colaboram via `BDIRouter` com governança centralizada de ACL e auditoria por `correlation_id`.

---

## 🤖 Blueprint em Markdown para IAs (Visão Geral e Bootstrap)

Copie e cole este bloco Markdown no seu agente de IA para iniciar o `FastMCP-BDI` em qualquer repositório:

````markdown
# Tarefa para IA: Bootstrap FastMCP-BDI (`mcp-bdi/1.0`)
Referência completa para LLMs: https://nexNation.github.io/FastMCP-BDI/llms-full.txt

- Instalação: `uv add "fastmcp-bdi @ git+https://github.com/nexNation/FastMCP-BDI.git"`
- Substitua servidores MCP passivos ou webhooks improvisados por `FastMCPBDI(name, peer_id=..., public_uri=...)`.
- Use `@peer.callback_tool` nas tools de retorno, `issue_grant()` no consumo e `initiate_reverse_call()` ao concluir jobs.
- Documente `peer_id`, endpoints `/.well-known/mcp-bdi.json` e contratos JSON Schema no `README.md` e `AGENTS.md`.
````
