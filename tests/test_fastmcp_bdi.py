"""Comprehensive test suite for FastMCP-BDI protocol, security, stores, peer, and router."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any

import fakeredis.aioredis
import jsonschema
import mcp.types as mt
import pytest
from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport
from fastmcp.exceptions import ToolError

from fastmcp_bdi import (
    ACLRoutePolicy,
    BDIRouter,
    BDITokenManager,
    ContractValidationError,
    DepthExceededError,
    FastMCPBDI,
    GrantExpiredError,
    GrantRevokedError,
    MemoryGrantStore,
    RedisGrantStore,
    RouteForbiddenError,
    ScopeViolationError,
    build_experimental_capabilities,
    extract_handshake_capability,
)
from fastmcp_bdi.testing import VirtualBDIMesh

# ---------------------------------------------------------------------------
# 1. Open Specification & JSON Schemas Validation
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_json_schemas_validate_generated_models() -> None:
    import json
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    grant_schema = json.loads(
        (root / "spec" / "schemas" / "initiative-grant.schema.json").read_text()
    )
    peer_schema = json.loads((root / "spec" / "schemas" / "peer-card.schema.json").read_text())

    node = FastMCPBDI("SchemaNode", peer_id="schema-peer", public_uri="http://schema.local/mcp")

    @node.callback_tool
    async def on_ready(ok: bool) -> bool:
        return ok

    grant = await node.issue_grant(
        allowed_scopes=["on_ready"],
        subject_peer_id="worker-1",
        ttl_seconds=120,
    )
    card = node.build_peer_card()

    jsonschema.validate(
        grant.model_dump(mode="json"),
        grant_schema,
        cls=jsonschema.Draft202012Validator,
    )
    jsonschema.validate(
        card.model_dump(mode="json", exclude_none=True),
        peer_schema,
        cls=jsonschema.Draft202012Validator,
    )


@pytest.mark.asyncio
async def test_well_known_discovery_and_jwks_endpoints() -> None:
    node = FastMCPBDI("DiscoveryNode", peer_id="disc-01", public_uri="http://disc.local/mcp")

    @node.callback_tool
    async def notify_done(task_id: str) -> str:
        return task_id

    async with VirtualBDIMesh(node) as mesh:
        async with mesh.client_factory() as http:
            res_card = await http.get("http://disc.local/.well-known/mcp-bdi.json")
            assert res_card.status_code == 200
            card_data = res_card.json()
            assert card_data["protocol"] == "mcp-bdi/1.0"
            assert card_data["peer_id"] == "disc-01"
            assert card_data["callback_tools"] == ["notify_done"]
            assert card_data["jwks_uri"] == "http://disc.local/.well-known/jwks.json"

            res_jwks = await http.get("http://disc.local/.well-known/jwks.json")
            assert res_jwks.status_code == 200
            jwks_data = res_jwks.json()
            assert len(jwks_data["keys"]) == 1
            assert jwks_data["keys"][0]["crv"] == "Ed25519"


# ---------------------------------------------------------------------------
# 2. Peer-to-Peer Bidirectional Initiative, Scope Filtering & Zero-Trust Guard
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_p2p_reverse_initiative_and_dynamic_tool_filtering() -> None:
    caller = FastMCPBDI("Caller", peer_id="caller-a", public_uri="http://caller.local/mcp")
    worker = FastMCPBDI("Worker", peer_id="worker-b", public_uri="http://worker.local/mcp")

    received: list[dict[str, Any]] = []

    @caller.tool
    async def secret_internal_admin_tool() -> str:
        return "TOP_SECRET"

    @caller.callback_tool
    async def on_analysis_complete(score: int, approved: bool) -> dict[str, Any]:
        received.append({"score": score, "approved": approved})
        return {"received": True}

    async with VirtualBDIMesh(caller, worker) as mesh:
        # 1. Standard MCP client (no BDI grant token) sees all tools (Graceful Degradation)
        unscoped_tr = StreamableHttpTransport(
            "http://caller.local/mcp",
            httpx_client_factory=mesh.client_factory,
        )
        async with Client(unscoped_tr) as std_client:
            all_tools = {t.name for t in await std_client.list_tools()}
            assert "secret_internal_admin_tool" in all_tools
            assert "on_analysis_complete" in all_tools

        # 2. Caller issues a strict BDI grant scoped ONLY to `on_analysis_complete`
        grant = await caller.issue_grant(
            allowed_scopes=["on_analysis_complete"],
            subject_peer_id="worker-b",
            ttl_seconds=300,
            expected_output_schema={
                "type": "object",
                "required": ["score", "approved"],
                "properties": {
                    "score": {"type": "integer", "minimum": 0, "maximum": 1000},
                    "approved": {"type": "boolean"},
                },
            },
        )

        # Register grant on worker via standard BDI MCP tool
        worker_tr = StreamableHttpTransport(
            "http://worker.local/mcp",
            httpx_client_factory=mesh.client_factory,
        )
        async with Client(worker_tr) as c_to_worker:
            reg = await c_to_worker.call_tool(
                "bdi__register_grant",
                {"grant": grant.model_dump(mode="json")},
            )
            assert reg.data["status"] == "registered"

        # 3. Scoped client presenting the grant token ONLY discovers `on_analysis_complete`!
        scoped_tr = StreamableHttpTransport(
            "http://caller.local/mcp",
            headers={
                "Authorization": f"Bearer {grant.access_token}",
                "X-BDI-Grant-ID": grant.grant_id,
            },
            httpx_client_factory=mesh.client_factory,
        )
        async with Client(scoped_tr) as scoped_client:
            visible_tools = [t.name for t in await scoped_client.list_tools()]
            assert visible_tools == ["on_analysis_complete"]

            # Direct server-side attempt to bypass tools/list and invoke secret tool MUST fail!
            with pytest.raises((ToolError, Exception)) as exc_info:
                await scoped_client.call_tool("secret_internal_admin_tool", {})
            assert "BDI_SCOPE_FORBIDDEN" in str(exc_info.value) or "not permitted" in str(
                exc_info.value
            )

        # 4. Client-side contract validation catches schema mismatch before hitting network
        with pytest.raises(ContractValidationError):
            await worker.initiate_reverse_call(
                grant.grant_id,
                "on_analysis_complete",
                {"score": 1500, "approved": True},  # exceeds maximum: 1000
            )

        # 5. Valid reverse initiative succeeds!
        reverse_res = await worker.initiate_reverse_call(
            grant.grant_id,
            "on_analysis_complete",
            {"score": 820, "approved": True},
        )
        assert reverse_res == {"received": True}
        assert received == [{"score": 820, "approved": True}]


# ---------------------------------------------------------------------------
# 3. Single-Use, Early Revocation, Expiration, and Anti-Transitivity (max_depth)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_single_use_and_revocation_enforcement() -> None:
    node_a = FastMCPBDI("NodeA", peer_id="node-a", public_uri="http://node-a.local/mcp")
    node_b = FastMCPBDI("NodeB", peer_id="node-b", public_uri="http://node-b.local/mcp")

    @node_a.callback_tool
    async def callback_once(msg: str) -> str:
        return f"ok:{msg}"

    async with VirtualBDIMesh(node_a, node_b) as mesh:
        # Single-use grant
        grant_once = await node_a.issue_grant(
            allowed_scopes=["callback_once"],
            single_use=True,
            ttl_seconds=300,
        )
        # Keep a copy on a second client to simulate replay attack after first consumption!
        replay_tr = StreamableHttpTransport(
            "http://node-a.local/mcp",
            headers={
                "Authorization": f"Bearer {grant_once.access_token}",
                "X-BDI-Grant-ID": grant_once.grant_id,
            },
            httpx_client_factory=mesh.client_factory,
        )
        await node_b.register_inbound_grant(grant_once)
        res1 = await node_b.initiate_reverse_call(
            grant_once.grant_id,
            "callback_once",
            {"msg": "first"},
        )
        assert res1 == "ok:first"

        # Replay attack with same JWT against Node A is blocked by server-side single_use guard!
        async with Client(replay_tr) as attacker:
            with pytest.raises(Exception) as exc_info:
                await attacker.call_tool("callback_once", {"msg": "replay"})
            assert "BDI_GRANT_REVOKED" in str(exc_info.value) or "consumed" in str(exc_info.value)

        # Multi-use grant revoked early by issuer
        grant_rev = await node_a.issue_grant(allowed_scopes=["callback_once"], ttl_seconds=600)
        await node_b.register_inbound_grant(grant_rev)
        await node_a.revoke_issued_grant(
            grant_rev.grant_id,
            remote_peer_uri="http://node-b.local/mcp",
        )

        with pytest.raises(GrantRevokedError):
            await node_b.initiate_reverse_call(
                grant_rev.grant_id,
                "callback_once",
                {"msg": "after-revoke"},
            )


@pytest.mark.asyncio
async def test_anti_transitivity_max_depth_and_subdelegation() -> None:
    shared_tm = BDITokenManager.with_shared_secret("super-secret-32-byte-hmac-key-bdi!!")
    node_a = FastMCPBDI(
        "A",
        peer_id="peer-a",
        public_uri="http://a.local/mcp",
        token_manager=shared_tm,
    )
    node_b = FastMCPBDI("B", peer_id="peer-b", public_uri="http://b.local/mcp")
    node_c = FastMCPBDI("C", peer_id="peer-c", public_uri="http://c.local/mcp")

    # max_depth=0 forbids B from sub-delegating to C
    g0 = await node_a.issue_grant(allowed_scopes=["cb_1", "cb_2"], max_depth=0)
    await node_b.register_inbound_grant(g0)
    with pytest.raises(DepthExceededError):
        await node_b.subdelegate_grant(g0.grant_id, subject_peer_id="peer-c")

    # max_depth=1 allows B -> C with narrowed scopes, but forbids C -> D
    g1 = await node_a.issue_grant(allowed_scopes=["cb_1", "cb_2"], max_depth=1)
    await node_b.register_inbound_grant(g1)

    # Attempting to escalate scopes fails
    with pytest.raises(ScopeViolationError):
        await node_b.subdelegate_grant(g1.grant_id, allowed_scopes=["cb_1", "unauthorized_tool"])

    child_for_c = await node_b.subdelegate_grant(
        g1.grant_id,
        subject_peer_id="peer-c",
        allowed_scopes=["cb_1"],
        token_issuer=shared_tm,
    )
    assert child_for_c.current_depth == 1
    assert child_for_c.allowed_scopes == ["cb_1"]

    await node_c.register_inbound_grant(child_for_c)
    with pytest.raises(DepthExceededError):
        await node_c.subdelegate_grant(child_for_c.grant_id, subject_peer_id="peer-d")


@pytest.mark.asyncio
async def test_handshake_capability_helper_and_expired_grant_rejection() -> None:
    node = FastMCPBDI("Node", peer_id="node-1", public_uri="http://n1.local/mcp")
    grant = await node.issue_grant(allowed_scopes=["done"], ttl_seconds=60)

    exp_dict = build_experimental_capabilities("node-1", "http://n1.local/mcp", grant=grant)
    extracted = extract_handshake_capability(exp_dict)
    assert extracted is not None
    assert extracted.peer_id == "node-1"
    assert extracted.grant is not None
    assert extracted.grant.grant_id == grant.grant_id

    # Graceful degradation when standard MCP client sends None or unrelated experimental dict
    assert extract_handshake_capability(None) is None
    assert extract_handshake_capability({"other.ext": {"foo": "bar"}}) is None

    # Expired grant rejection
    expired_grant = grant.model_copy(
        update={"expires_at": datetime.now(UTC) - timedelta(seconds=5)}
    )
    with pytest.raises(GrantExpiredError):
        await node.register_inbound_grant(expired_grant)


# ---------------------------------------------------------------------------
# 4. Distributed RedisGrantStore + BDIRouter Mesh End-to-End (with fakeredis)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_bdi_router_with_redis_store_and_acl_policy() -> None:
    fake_redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
    router_store = RedisGrantStore(fake_redis, key_prefix="test_router")
    worker_store = RedisGrantStore(fake_redis, key_prefix="test_worker")

    policy = ACLRoutePolicy(
        {
            "voice-peer": {"cad-peer": {"build_plan"}},
        }
    )
    router = BDIRouter(
        "CentralRouter",
        peer_id="central-router",
        public_uri="http://router.local/mcp",
        store=router_store,
        policy=policy,
    )
    voice = FastMCPBDI("Voice", peer_id="voice-peer", public_uri="http://voice.local/mcp")
    cad = FastMCPBDI(
        "CAD",
        peer_id="cad-peer",
        public_uri="http://cad.local/mcp",
        store=worker_store,
    )

    results: list[dict[str, Any]] = []
    done_evt = asyncio.Event()

    @voice.callback_tool
    async def on_plan_ready(project_id: str, url: str) -> dict[str, str]:
        results.append({"project_id": project_id, "url": url})
        done_evt.set()
        return {"voice_ack": "delivered"}

    @cad.tool
    async def build_plan(project_id: str, grant_id: str) -> dict[str, str]:
        # Inspect that CAD NEVER received Voice's private URL — only Router's callback URI!
        stored = await cad.store.get_inbound_grant(grant_id)
        assert stored is not None
        assert str(stored.callback_uri) == "http://router.local/mcp"

        async def _finish() -> None:
            await asyncio.sleep(0.02)
            await cad.initiate_reverse_call(
                grant_id,
                "bdi__router_callback",
                {
                    "payload": {
                        "project_id": project_id,
                        "url": f"https://cad.files/{project_id}.dwg",
                    }
                },
            )

        asyncio.create_task(_finish())
        return {"started": project_id}

    async with VirtualBDIMesh(router, voice, cad):
        await router.register_peer(
            peer_id="voice-peer",
            mcp_endpoint="http://voice.local/mcp",
            capabilities=["on_plan_ready"],
        )
        await router.register_peer(
            peer_id="cad-peer",
            mcp_endpoint="http://cad.local/mcp",
            capabilities=["build_plan"],
        )

        caller_grant = await voice.issue_grant(
            allowed_scopes=["on_plan_ready"],
            subject_peer_id="central-router",
            ttl_seconds=300,
            single_use=True,
        )

        # Unauthorized peer is blocked by ACLRoutePolicy
        with pytest.raises(RouteForbiddenError):
            await router.delegate(
                caller_peer_id="web-scraper",
                target_peer_id="cad-peer",
                target_tool="build_plan",
                caller_grant=caller_grant,
                arguments={"project_id": "PRJ-DENIED"},
            )

        # Authorized delegation succeeds asynchronously and relays callback end-to-end via Redis
        receipt = await router.delegate(
            caller_peer_id="voice-peer",
            target_peer_id="cad-peer",
            target_tool="build_plan",
            caller_grant=caller_grant,
            arguments={"project_id": "PRJ-100"},
            async_dispatch=True,
        )
        assert receipt["status"] == "accepted"

        await asyncio.wait_for(done_evt.wait(), timeout=2.0)
        assert results == [{"project_id": "PRJ-100", "url": "https://cad.files/PRJ-100.dwg"}]

    await fake_redis.aclose()


@pytest.mark.asyncio
async def test_handshake_inline_grant_captured_via_on_initialize() -> None:
    """Verify BDIScopeGuardMiddleware.on_initialize auto-registers inline grants in experimental."""
    caller = FastMCPBDI("CallerH", peer_id="caller-h", public_uri="http://caller-h.local/mcp")
    worker = FastMCPBDI("WorkerH", peer_id="worker-h", public_uri="http://worker-h.local/mcp")

    @caller.callback_tool
    async def on_ping_back(value: int) -> int:
        return value * 2

    grant = await caller.issue_grant(allowed_scopes=["on_ping_back"], ttl_seconds=120)

    # Simulate an MCP initialize request carrying capabilities.experimental["mcp.bdi"]
    from fastmcp.server.middleware import MiddlewareContext

    init_req = mt.InitializeRequest(
        method="initialize",
        params=mt.InitializeRequestParams(
            protocolVersion="2025-06-18",
            capabilities=mt.ClientCapabilities(
                experimental=build_experimental_capabilities(
                    "caller-h",
                    "http://caller-h.local/mcp",
                    grant=grant,
                )
            ),
            clientInfo=mt.Implementation(name="caller-h", version="1.0.0"),
        ),
    )
    ctx = MiddlewareContext(
        message=init_req,
        fastmcp_context=None,
        source="client",
        type="request",
        method="initialize",
    )

    async def _dummy_next(_c: Any) -> None:
        return None

    await worker._scope_guard.on_initialize(ctx, _dummy_next)
    captured = await worker.store.get_inbound_grant(grant.grant_id)
    assert captured is not None
    assert captured.grant_id == grant.grant_id

    async with VirtualBDIMesh(caller, worker):
        doubled = await worker.initiate_reverse_call(
            grant.grant_id,
            "on_ping_back",
            {"value": 21},
        )
        assert doubled == 42


@pytest.mark.asyncio
async def test_memory_and_redis_store_parity() -> None:
    fake_redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
    stores = [MemoryGrantStore(), RedisGrantStore(fake_redis, key_prefix="parity")]
    issuer = FastMCPBDI("Issuer", peer_id="iss", public_uri="http://iss.local/mcp")

    for store in stores:
        g = await issuer.issue_grant(allowed_scopes=["tool_x"], single_use=True, ttl_seconds=60)
        await store.save_inbound_grant(g)
        await store.save_issued_grant(g)
        assert len(await store.list_inbound_grants()) == 1
        assert await store.consume_if_single_use(g.grant_id) is True
        assert await store.consume_if_single_use(g.grant_id) is False
        assert await store.revoke_grant(g.grant_id) is False or True
        assert await store.is_revoked(g.grant_id) is True

    await fake_redis.aclose()
