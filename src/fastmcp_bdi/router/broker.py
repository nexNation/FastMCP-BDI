"""Agnostic Hub-and-Spoke Session Broker and Reverse-Initiative Router (BDIRouter)."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from typing import Any

from fastmcp import Client
from fastmcp.server.dependencies import get_http_headers

from fastmcp_bdi.peer import FastMCPBDI
from fastmcp_bdi.protocol.errors import (
    GrantExpiredError,
    GrantNotFoundError,
    GrantRevokedError,
    InvalidTokenError,
    PeerNotFoundError,
    RouteForbiddenError,
    ScopeViolationError,
)
from fastmcp_bdi.protocol.grants import (
    InitiativeGrant,
    MediatedRouteRecord,
    RegisteredPeer,
)
from fastmcp_bdi.router.policy import AllowAllRoutePolicy, RoutePolicy
from fastmcp_bdi.security.jwt_manager import BDITokenManager
from fastmcp_bdi.store.base import GrantStore

logger = logging.getLogger(__name__)


class BDIRouter(FastMCPBDI):
    """Domain-agnostic MCP-BDI Session Broker decoupling peers across networks and time scales.

    Features:
    - Dynamic peer registration (`bdi__register_peer`, `bdi__list_peers`).
    - Pluggable ACL governance (`RoutePolicy`) without domain coupling.
    - Proxy Grant minting: target workers receive a callback grant pointing ONLY to the Router,
      hiding caller internal URLs and original tokens.
    - Pace translation (backpressure): supports immediate async dispatch (`async_dispatch=True`)
      so low-latency callers (Voice, Omnichannel) receive a `task_id` in milliseconds while
      heavy workers (CAD, batch jobs, external scrapers) execute for minutes or hours.
    - Mediated reverse callback (`bdi__router_callback`) validating JWT binding, TTL, schema
      contracts, and forwarding the result back to the original caller.
    """

    def __init__(
        self,
        name: str = "BDI-Session-Router",
        *,
        peer_id: str = "bdi-router",
        public_uri: str,
        store: GrantStore | None = None,
        token_manager: BDITokenManager | None = None,
        policy: RoutePolicy | None = None,
        require_auth: bool = False,
        httpx_client_factory: Callable[..., Any] | None = None,
        **kwargs: Any,
    ) -> None:
        self.policy: RoutePolicy = policy or AllowAllRoutePolicy()
        self._background_tasks: set[asyncio.Task[Any]] = set()
        self._audit_trail: list[dict[str, Any]] = []

        super().__init__(
            name=name,
            peer_id=peer_id,
            public_uri=public_uri,
            store=store,
            token_manager=token_manager,
            require_auth=require_auth,
            httpx_client_factory=httpx_client_factory,
            **kwargs,
        )
        self._register_router_tools()

    @property
    def audit_trail(self) -> list[dict[str, Any]]:
        """In-memory snapshot of recent routing events keyed by correlation_id."""
        return list(self._audit_trail)

    def _record_audit(self, event: str, **fields: Any) -> None:
        self._audit_trail.append({"event": event, **fields})
        if len(self._audit_trail) > 1000:
            self._audit_trail.pop(0)

    async def register_peer(
        self,
        *,
        peer_id: str,
        mcp_endpoint: str,
        name: str | None = None,
        capabilities: list[str] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> RegisteredPeer:
        """Programmatically register a peer node in the router directory."""
        peer = RegisteredPeer(
            peer_id=peer_id,
            name=name or peer_id,
            mcp_endpoint=mcp_endpoint,  # type: ignore[arg-type]
            capabilities=capabilities or [],
            metadata=metadata or {},
        )
        await self.store.save_peer(peer)
        self._record_audit("peer_registered", peer_id=peer_id, endpoint=mcp_endpoint)
        return peer

    def _register_router_tools(self) -> None:
        @self.tool(name="bdi__register_peer", tags={"bdi:router"})
        async def register_peer_tool(
            peer_id: str,
            mcp_endpoint: str,
            name: str | None = None,
            capabilities: list[str] | None = None,
            metadata: dict[str, Any] | None = None,
        ) -> dict[str, Any]:
            """Register or update a peer node and its capabilities in the BDI Router."""
            peer = await self.register_peer(
                peer_id=peer_id,
                mcp_endpoint=mcp_endpoint,
                name=name,
                capabilities=capabilities,
                metadata=metadata,
            )
            return {
                "status": "registered",
                "peer_id": peer.peer_id,
                "mcp_endpoint": str(peer.mcp_endpoint),
                "capabilities": peer.capabilities,
            }

        @self.tool(name="bdi__list_peers", tags={"bdi:router"})
        async def list_peers_tool(capability: str | None = None) -> list[dict[str, Any]]:
            """List active peers registered in the router, optionally filtered by capability."""
            peers = await self.store.list_peers()
            if capability:
                peers = [p for p in peers if capability in p.capabilities]
            return [p.model_dump(mode="json") for p in peers]

        @self.tool(name="bdi__delegate", tags={"bdi:router"})
        async def delegate_tool(
            caller_peer_id: str,
            target_peer_id: str,
            target_tool: str,
            caller_grant: dict[str, Any],
            arguments: dict[str, Any] | None = None,
            default_callback_tool: str | None = None,
            inject_grant_id_param: str | None = "grant_id",
            async_dispatch: bool = True,
        ) -> dict[str, Any]:
            """Delegate a task to target_peer_id via an isolated Router Proxy Grant."""
            return await self.delegate(
                caller_peer_id=caller_peer_id,
                target_peer_id=target_peer_id,
                target_tool=target_tool,
                caller_grant=caller_grant,
                arguments=arguments,
                default_callback_tool=default_callback_tool,
                inject_grant_id_param=inject_grant_id_param,
                async_dispatch=async_dispatch,
            )

        @self.callback_tool(name="bdi__router_callback")
        async def router_callback_tool(
            payload: dict[str, Any],
            callback_tool: str | None = None,
            proxy_grant_id: str | None = None,
        ) -> dict[str, Any]:
            """Receive reverse initiative from a worker peer and relay it to the original caller."""
            headers = get_http_headers(
                include={"authorization", "x-bdi-grant-id", "x-bdi-caller-peer-id"}
            )
            auth_header = headers.get("authorization", "")
            verified_grant_id: str | None = None

            if auth_header.lower().startswith("bearer "):
                raw_token = auth_header[7:].strip()
                claims = await self.token_manager.verify_token(
                    raw_token,
                    expected_audience=self.peer_id,
                )
                verified_grant_id = claims.grant_id
                if proxy_grant_id and proxy_grant_id != verified_grant_id:
                    raise InvalidTokenError(
                        "proxy_grant_id argument does not match authenticated Bearer token jti."
                    )

            effective_grant_id = (
                verified_grant_id or headers.get("x-bdi-grant-id") or proxy_grant_id
            )
            if not effective_grant_id:
                raise InvalidTokenError("Missing authenticated proxy grant ID on router callback.")

            return await self.relay_reverse_callback(
                proxy_grant_id=effective_grant_id,
                payload=payload,
                callback_tool=callback_tool,
            )

        @self.tool(name="bdi__revoke_route", tags={"bdi:router"})
        async def revoke_route_tool(proxy_grant_id: str) -> dict[str, Any]:
            """Cancel and revoke an active mediated route immediately."""
            revoked = await self.revoke_route(proxy_grant_id)
            return {
                "status": "revoked" if revoked else "not_found",
                "proxy_grant_id": proxy_grant_id,
            }

    async def delegate(
        self,
        *,
        caller_peer_id: str,
        target_peer_id: str,
        target_tool: str,
        caller_grant: InitiativeGrant | dict[str, Any],
        arguments: dict[str, Any] | None = None,
        default_callback_tool: str | None = None,
        inject_grant_id_param: str | None = "grant_id",
        async_dispatch: bool = True,
    ) -> dict[str, Any]:
        """Mediate a cross-peer delegation and mint an isolated Router Proxy Grant."""
        if not await self.policy.is_allowed(caller_peer_id, target_peer_id, target_tool):
            self._record_audit(
                "route_denied",
                caller=caller_peer_id,
                target=target_peer_id,
                tool=target_tool,
            )
            raise RouteForbiddenError(
                f"Router policy denied '{caller_peer_id}' -> '{target_peer_id}.{target_tool}'."
            )

        target_peer = await self.store.get_peer(target_peer_id)
        if target_peer is None:
            raise PeerNotFoundError(f"Target peer '{target_peer_id}' is not registered in router.")

        parsed_caller_grant = (
            caller_grant
            if isinstance(caller_grant, InitiativeGrant)
            else InitiativeGrant.model_validate(caller_grant)
        )
        if parsed_caller_grant.is_expired():
            raise GrantExpiredError(f"Caller grant '{parsed_caller_grant.grant_id}' is expired.")

        ttl_seconds = max(1, parsed_caller_grant.ttl_remaining_seconds())
        chosen_cb_tool = default_callback_tool or parsed_caller_grant.allowed_scopes[0]
        if (
            "*" not in parsed_caller_grant.allowed_scopes
            and chosen_cb_tool not in parsed_caller_grant.allowed_scopes
        ):
            raise ScopeViolationError(
                f"default_callback_tool '{chosen_cb_tool}' is not in caller_grant.allowed_scopes."
            )

        proxy_grant = await self.issue_grant(
            allowed_scopes=["bdi__router_callback"],
            subject_peer_id=target_peer_id,
            ttl_seconds=ttl_seconds,
            correlation_id=parsed_caller_grant.correlation_id,
            max_depth=0,
            single_use=parsed_caller_grant.single_use,
            metadata={
                "delegated_by": self.peer_id,
                "target_tool": target_tool,
                "expected_payload_schema": parsed_caller_grant.expected_output_schema,
            },
        )

        route = MediatedRouteRecord(
            correlation_id=parsed_caller_grant.correlation_id,
            caller_peer_id=caller_peer_id,
            target_peer_id=target_peer_id,
            target_tool=target_tool,
            proxy_grant_id=proxy_grant.grant_id,
            caller_grant=parsed_caller_grant,
            default_callback_tool=chosen_cb_tool,
            expires_at=proxy_grant.expires_at,
        )
        await self.store.save_route(route)

        call_args = dict(arguments or {})
        if inject_grant_id_param:
            call_args[inject_grant_id_param] = proxy_grant.grant_id

        self._record_audit(
            "route_accepted",
            route_id=route.route_id,
            task_id=route.task_id,
            correlation_id=route.correlation_id,
            caller=caller_peer_id,
            target=target_peer_id,
            tool=target_tool,
            proxy_grant_id=proxy_grant.grant_id,
        )

        if async_dispatch:
            task = asyncio.create_task(
                self._dispatch_to_target(
                    target_endpoint=str(target_peer.mcp_endpoint),
                    proxy_grant=proxy_grant,
                    target_tool=target_tool,
                    call_args=call_args,
                    route=route,
                )
            )
            self._background_tasks.add(task)
            task.add_done_callback(self._background_tasks.discard)
            dispatch_result = None
        else:
            dispatch_result = await self._dispatch_to_target(
                target_endpoint=str(target_peer.mcp_endpoint),
                proxy_grant=proxy_grant,
                target_tool=target_tool,
                call_args=call_args,
                route=route,
            )

        response: dict[str, Any] = {
            "status": "accepted",
            "task_id": route.task_id,
            "route_id": route.route_id,
            "correlation_id": route.correlation_id,
            "proxy_grant_id": proxy_grant.grant_id,
            "expires_at": route.expires_at.isoformat(),
        }
        if not async_dispatch:
            response["dispatch_result"] = dispatch_result
        return response

    async def _dispatch_to_target(
        self,
        *,
        target_endpoint: str,
        proxy_grant: InitiativeGrant,
        target_tool: str,
        call_args: dict[str, Any],
        route: MediatedRouteRecord,
    ) -> Any:
        try:
            transport = self._build_http_transport(
                url=target_endpoint,
                headers={
                    "X-BDI-Correlation-ID": route.correlation_id,
                    "X-BDI-Caller-Peer-ID": self.peer_id,
                },
            )
            async with Client(transport) as target_client:
                await target_client.call_tool(
                    "bdi__register_grant",
                    {"grant": proxy_grant.model_dump(mode="json")},
                )
                result = await target_client.call_tool(target_tool, call_args)
                self._record_audit(
                    "target_dispatched",
                    task_id=route.task_id,
                    correlation_id=route.correlation_id,
                    target=route.target_peer_id,
                )
                return result.data
        except Exception as exc:
            logger.exception("Failed dispatching task %s to %s", route.task_id, target_endpoint)
            self._record_audit(
                "target_dispatch_failed",
                task_id=route.task_id,
                correlation_id=route.correlation_id,
                error=str(exc),
            )
            if not self._background_tasks:
                raise
            return None

    async def relay_reverse_callback(
        self,
        *,
        proxy_grant_id: str,
        payload: dict[str, Any],
        callback_tool: str | None = None,
    ) -> dict[str, Any]:
        """Validate a worker's reverse callback and relay it to the originating caller."""
        route = await self.store.get_route_by_proxy_grant(proxy_grant_id)
        if route is None:
            if await self.store.is_revoked(proxy_grant_id):
                raise GrantRevokedError(f"Route for grant '{proxy_grant_id}' was revoked.")
            raise GrantNotFoundError(f"No active mediated route found for '{proxy_grant_id}'.")

        caller_grant = route.caller_grant
        if caller_grant.is_expired():
            await self.store.delete_route(proxy_grant_id)
            raise GrantExpiredError(f"Caller grant '{caller_grant.grant_id}' has expired.")

        target_cb_tool = callback_tool or route.default_callback_tool
        if (
            "*" not in caller_grant.allowed_scopes
            and target_cb_tool not in caller_grant.allowed_scopes
        ):
            raise ScopeViolationError(
                f"Callback tool '{target_cb_tool}' is not permitted by caller grant "
                f"(allowed_scopes={caller_grant.allowed_scopes})."
            )

        # Validate contract against original caller's expected_output_schema before relaying
        caller_grant.validate_payload_contract(payload)

        headers = {
            "Authorization": f"Bearer {caller_grant.access_token}",
            "X-BDI-Grant-ID": caller_grant.grant_id,
            "X-BDI-Correlation-ID": route.correlation_id,
            "X-BDI-Caller-Peer-ID": self.peer_id,
        }
        transport = self._build_http_transport(
            url=str(caller_grant.callback_uri),
            headers=headers,
        )
        async with Client(transport) as caller_client:
            caller_res = await caller_client.call_tool(target_cb_tool, payload)

        if caller_grant.single_use:
            await self.store.delete_route(proxy_grant_id)

        self._record_audit(
            "callback_relayed",
            route_id=route.route_id,
            task_id=route.task_id,
            correlation_id=route.correlation_id,
            from_peer=route.target_peer_id,
            to_peer=route.caller_peer_id,
            callback_tool=target_cb_tool,
        )

        return {
            "status": "relayed",
            "task_id": route.task_id,
            "correlation_id": route.correlation_id,
            "caller_response": caller_res.data,
        }

    async def revoke_route(self, proxy_grant_id: str) -> bool:
        """Revoke a mediated route and its proxy grant immediately."""
        route = await self.store.get_route_by_proxy_grant(proxy_grant_id)
        await self.store.revoke_grant(proxy_grant_id)
        deleted = await self.store.delete_route(proxy_grant_id)
        if route is not None:
            self._record_audit(
                "route_revoked",
                route_id=route.route_id,
                task_id=route.task_id,
                correlation_id=route.correlation_id,
            )
            target_peer = await self.store.get_peer(route.target_peer_id)
            if target_peer is not None:
                try:
                    transport = self._build_http_transport(url=str(target_peer.mcp_endpoint))
                    async with Client(transport) as target_client:
                        await target_client.call_tool(
                            "bdi__revoke_grant",
                            {"grant_id": proxy_grant_id},
                        )
                except Exception:
                    logger.debug("Best-effort remote revoke notification skipped.", exc_info=True)
        return deleted

    async def wait_pending_dispatches(self) -> None:
        """Await any currently running background dispatch tasks (helpful in tests & shutdown)."""
        if self._background_tasks:
            await asyncio.gather(*list(self._background_tasks), return_exceptions=True)
