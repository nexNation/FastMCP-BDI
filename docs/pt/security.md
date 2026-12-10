# Segurança Zero-Trust e Anti-*Confused Deputy*

Permitir que nós remotos abram sessões reversas exige validação zero-trust rigorosa no perímetro. O `FastMCP-BDI` impõe autorização tanto na **camada criptográfica JWT** quanto no **middleware do protocolo MCP**.

---

## 1. Gerenciamento Criptográfico de Tokens (`BDITokenManager`)

Por padrão, todo nó `FastMCPBDI` gera um par de chaves assimétricas **Ed25519 (`EdDSA`)** e publica sua chave de verificação em `GET /.well-known/jwks.json`.

Modos suportados:

- **Assimétrico Ed25519 (`EdDSA`, padrão):** Assinaturas compactas e rápidas com exportação JWKS automática.
- **Assimétrico RSA (`RS256`):** Exportação completa RFC 7517 RSA JWKS.
- **Segredo Compartilhado (`HS256`):** `BDITokenManager.with_shared_secret(...)` (exige ≥ 32 bytes conforme RFC 7518).
- **IdP Externo / OAuth2 (`jwks_url` ou `external_verifier`):** Integração direta com Keycloak, Auth0, Google Cloud IAM ou introspecção OAuth2 customizada.

---

## 2. Filtro Dinâmico de Menor Privilégio (`BDIScopeGuardMiddleware`)

Mesmo que um servidor `FastMCPBDI` tenha **50 ferramentas internas registradas**, um parceiro conectado com um token de `InitiativeGrant` restrito a `["on_task_finished"]`:

1. **Não descobre ferramentas internas:** `on_list_tools` filtra `tools/list` e exibe **apenas** `on_task_finished`.
2. **Não executa ferramentas fora do escopo:** `on_call_tool` bloqueia qualquer chamada não autorizada (incluindo tools `bdi__*`) com erro JSON-RPC `-32003 BDI_SCOPE_FORBIDDEN` antes da função Python rodar.
3. **Não viola o contrato de retorno:** Quando `expected_output_schema` está definido, o payload é validado contra JSON Schema Draft 2020-12 tanto antes do envio quanto na chegada ao servidor (`-32007 BDI_CONTRACT_VIOLATION`).

---

## 3. Uso Único Atômico e Revogação Antecipada

- **Prevenção de Replay (`single_use=True`):** Assim que um grant de uso único executa seu `tools/call`, `consume_if_single_use()` o marca atomicamente como consumido (`SET key 1 EX ttl NX` no Redis). Qualquer segunda tentativa falha com `-32004 BDI_GRANT_REVOKED`.
- **Revogação Antecipada:** Se uma tarefa for cancelada antes do TTL vencer, `await peer.revoke_issued_grant(grant_id)` invalida o token imediatamente.

---

## 4. Anti-Transitividade (`max_depth`)

Para impedir a vulnerabilidade **Confused Deputy** (onde A autoriza B, e B repassa secretamente essa autorização para um nó C não confiável):

- `InitiativeGrant.max_depth` nasce em **`0`** por padrão (apenas retorno direto).
- Tentar `await peer_b.subdelegate_grant(grant_id, ...)` quando `current_depth >= max_depth` dispara `DepthExceededError` (`-32006 BDI_DEPTH_EXCEEDED`).
- Quando `max_depth > 0`, `subdelegate_grant()` obriga redução estrita de escopos (`escopos_filho ⊆ escopos_pai`) e teto de expiração (`exp_filho ≤ exp_pai`).

---

## 5. Guarda de Perímetro ASGI Independente de Framework (`BDIASGIMiddleware` — `v0.2.0+`)

Para blindar projetos em produção contra mudanças internas de framework, o `fastmcp_bdi` também fornece o `BDIASGIMiddleware`: um middleware 100% ASGI puro (HTTP/JSON-RPC) que valida JWTs, `X-BDI-Grant-ID`, `allowed_scopes`, revogações e consumo `single_use` diretamente na borda Starlette / FastAPI / SDK oficial `mcp`, sem acoplamento às classes internas de middleware do FastMCP.

---

## 🤖 Blueprint em Markdown para IAs (Auditoria e Implementação Zero-Trust)

````markdown
# Tarefa para IA: Impor Segurança Zero-Trust no FastMCP-BDI
Contexto: https://nexNation.github.io/FastMCP-BDI/llms-full.txt

1. INSTALAÇÃO:
   Instale `fastmcp-bdi` (já inclui `pyjwt[crypto]`) via `uv add "fastmcp-bdi @ git+https://github.com/nexNation/FastMCP-BDI.git"`.
2. REGRAS DE IMPLEMENTAÇÃO DE SEGURANÇA:
   - Prefira chaves assimétricas `BDITokenManager.with_generated_ed25519()` (ou `jwks_url` externo); se usar `HS256`, exija segredo >= 32 bytes.
   - Nunca emita `allowed_scopes=["*"]` em produção; liste os nomes exatos das `@peer.callback_tool`.
   - Ative `single_use=True` em jobs únicos e mantenha `max_depth=0` salvo quando `subdelegate_grant()` for explicitamente exigido.
3. DOCUMENTAÇÃO DE SEGURANÇA:
   - Documente `/.well-known/jwks.json`, políticas de TTL, gatilhos de revogação (`revoke_issued_grant`) e limites `max_depth`.
````
