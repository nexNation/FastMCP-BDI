# Arquitetura e Roteador Agnóstico (`BDIRouter`)

O `FastMCP-BDI` separa completamente o **roteamento agnóstico de protocolo** das **regras de negócio de cada aplicação**.

---

## As 4 Primitivas Universais do Núcleo

1. **Identidade e Descoberta Neutra (`PeerCard`):** Todo nó expõe `/.well-known/mcp-bdi.json` anunciando suas capacidades técnicas (`peer_id`, `mcp_endpoint`, `auth_algorithms`, `jwks_uri`, `callback_tools`).
2. **Envelope de Concessão Reversa (`InitiativeGrant`):** Contrato autossuficiente com `grant_id`, `correlation_id`, `callback_uri`, `access_token`, `allowed_scopes`, `expires_at`, `max_depth`, `single_use` e `expected_output_schema`.
3. **Primitivas de Ciclo de Vida (`bdi__*`):** Tools nativas (`bdi__register_grant`, `bdi__revoke_grant`, `bdi__grant_status`) e suporte inline no handshake (`capabilities.experimental["mcp.bdi"]`).
4. **Session Broker Baseado em Escopo (`BDIRouter`):** Switch puro de mensagens e validador OAuth/ACL sem nenhuma regra de negócio embutida.

---

## Topologia Hub-and-Spoke com `BDIRouter`

Em estúdios com agentes e serviços de ritmos opostos — por exemplo, um **Agente de Voz** (milissegundos) conversando com um **Agente AutoCAD** (minutos atrás de NAT local) e um **Chat Omnichannel** — o acoplamento ponto-a-ponto gera fragilidade.

O `BDIRouter` centraliza governança, tradução de ritmo e isolamento de rede:

```mermaid
flowchart LR
    V["📞 Agente de Voz<br/>(Latência em ms)"]
    O["💬 Gateway Omnichannel<br/>(Determinístico)"]
    R{{"🛡️ BDIRouter<br/>ACLRoutePolicy + Proxy Grants<br/>Memory / Redis Store"}}
    C["📐 Workstation AutoCAD<br/>(Atrás de NAT / Tarefa Longa)"]
    W["⚙️ Worker em Lote<br/>(Jobs Assíncronos)"]

    V -- "1. bdi__delegate + Grant Original" --> R
    O -- "1. bdi__delegate + Grant Original" --> R
    R -- "2. Proxy Grant (callback_uri = Router)" --> C
    R -- "2. Proxy Grant (callback_uri = Router)" --> W
    C -. "3. bdi__router_callback" .-> R
    W -. "3. bdi__router_callback" .-> R
    R -. "4. Relay validado ao Chamador" .-> V
    R -. "4. Relay validado ao Chamador" .-> O
```

### Ganhos Diretos do `BDIRouter`

- **Isolamento Total de Rede e Credenciais:** Quando o Nó A delega ao Nó B pelo Roteador, o Roteador grava `proxy_grant_id -> caller_grant` no Redis/Memória e emite um **Proxy Grant** apontando `callback_uri` para o **próprio Roteador**. O Nó B nunca descobre o IP/URL interna nem o token do Nó A.
- **Tradução de Ritmo (Despacho Não-Bloqueante):** Com `async_dispatch=True`, `router.delegate(...)` valida a política, agenda o envio em background e devolve um recibo `accepted` (`task_id`, `route_id`, `correlation_id`) em ~1ms.
- **Governança Declarativa (`ACLRoutePolicy`):**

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

---

## Stores Plugáveis (`GrantStore`)

| Store | Ideal Para | Mecanismo de TTL e Concorrência |
|---|---|---|
| `MemoryGrantStore` | Desenvolvimento local, testes unitários, serviço single-process | `asyncio.Lock` com limpeza automática de itens expirados |
| `SQLiteGrantStore` | Serviços bare-metal single-host resilientes a restart (zero dependências extras) | SQLite em modo WAL + expurgo automático indexado por `expires_ts` |
| `RedisGrantStore` | Clusters multi-worker e instâncias distribuídas do `BDIRouter` | `SET ... EX <ttl>` nativo do Redis + consumo atômico `SET NX` |

---

## Barramento Declarativo de Eventos (`bdi__subscribe` / `bdi__publish_event`)

Para eliminar definitivamente webhooks REST ponto-a-ponto, o `BDIRouter` suporta subscrições declarativas baseadas em `InitiativeGrant` com tópicos glob (`message.*`), isolamento multi-tenant (`tenant_id`), filtros de atributos (`filters`), validação de `expected_output_schema` e *fan-out* multi-assinante através das tools `bdi__subscribe`, `bdi__unsubscribe`, `bdi__list_subscriptions` e `bdi__publish_event`.

---

## 🤖 Blueprint em Markdown para IAs (`BDIRouter` e Arquitetura Multi-Nó)

````markdown
# Tarefa para IA: Arquitetar e Implementar um Roteador BDIRouter
Contexto: https://nexNation.github.io/FastMCP-BDI/llms-full.txt

1. INSTALAÇÃO:
   `uv add "fastmcp-bdi[redis] @ git+https://github.com/nexNation/FastMCP-BDI.git"`
2. IMPLEMENTAÇÃO:
   - Instancie `BDIRouter(name, peer_id=..., public_uri=..., store=RedisGrantStore.from_url(...), policy=ACLRoutePolicy({...}))`.
   - Registre cada nó especialista com `await router.register_peer(peer_id=..., mcp_endpoint=..., capabilities=[...])`.
   - Delegue tarefas longas com `await router.delegate(..., async_dispatch=True)` e garanta que os workers chamem `bdi__router_callback` usando o `grant_id` recebido.
3. DOCUMENTAÇÃO:
   - Inclua diagrama Mermaid Hub-and-Spoke, matriz completa `ACLRoutePolicy` e trilha `correlation_id` na documentação Markdown da arquitetura.
````
