"""Agnostic Hub-and-Spoke Session Broker, Event Bus, and Reverse-Initiative Router (BDIRouter)."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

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
    EventSubscriptionRecord,
    InitiativeGrant,
    MediatedRouteRecord,
    RegisteredPeer,
)
from fastmcp_bdi.router.policy import AllowAllRoutePolicy, RoutePolicy
from fastmcp_bdi.security.jwt_manager import BDITokenManager
from fastmcp_bdi.security.sealer import RouteSealer
from fastmcp_bdi.store.base import GrantStore

logger = logging.getLogger(__name__)

CallerResolver = Callable[[], str | None]
TenantResolver = Callable[[], str | None]
OutboundHeadersResolver = Callable[[str, str, str | None, str], dict[str, str]]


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
    - Declarative Event Subscriptions (`bdi__subscribe`, `bdi__unsubscribe`,
      `bdi__list_subscriptions`, `bdi__publish_event`) replacing point-to-point REST webhooks
      with single-click bidirectional initiative grants and multi-subscriber fan-out.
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
        stateless_jwe: bool = True,
        sealing_secret: str | bytes | None = None,
        route_sealer: RouteSealer | None = None,
        require_auth: bool = False,
        httpx_client_factory: Callable[..., Any] | None = None,
        caller_resolver: CallerResolver | None = None,
        tenant_resolver: TenantResolver | None = None,
        outbound_headers_resolver: OutboundHeadersResolver | None = None,
        **kwargs: Any,
    ) -> None:
        self.policy: RoutePolicy = policy or AllowAllRoutePolicy()
        self.stateless_jwe = stateless_jwe
        self.route_sealer: RouteSealer = route_sealer or RouteSealer(sealing_secret)
        self._caller_resolver = caller_resolver
        self._tenant_resolver = tenant_resolver
        self._outbound_headers_resolver = outbound_headers_resolver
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

    def _resolve_verified_peer_id(self, requested_peer_id: str | None, field_name: str) -> str:
        authenticated = self._caller_resolver() if self._caller_resolver is not None else None
        if authenticated:
            if requested_peer_id and requested_peer_id != authenticated:
                raise RouteForbiddenError(
                    f"Authenticated peer '{authenticated}' cannot act as "
                    f"{field_name}='{requested_peer_id}'."
                )
            return authenticated
        if not requested_peer_id:
            raise InvalidTokenError(f"Missing required '{field_name}'.")
        return requested_peer_id

    def _resolve_effective_tenant(self, explicit_tenant_id: str | None) -> str | None:
        if explicit_tenant_id:
            return explicit_tenant_id
        if self._tenant_resolver is not None:
            return self._tenant_resolver()
        headers = get_http_headers(include={"x-tenant-id"})
        return headers.get("x-tenant-id") or None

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
            mcp_endpoint: str,
            peer_id: str | None = None,
            name: str | None = None,
            capabilities: list[str] | None = None,
            metadata: dict[str, Any] | None = None,
        ) -> dict[str, Any]:
            """Register or update a peer node and its capabilities in the BDI Router."""
            resolved_peer = self._resolve_verified_peer_id(peer_id, "peer_id")
            peer = await self.register_peer(
                peer_id=resolved_peer,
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

        @self.tool(name="bdi__list_peers", tags={"bdi:router", "leitura"})
        async def list_peers_tool(capability: str | None = None) -> list[dict[str, Any]]:
            """List active peers registered in the router, optionally filtered by capability."""
            peers = await self.store.list_peers()
            if capability:
                peers = [p for p in peers if capability in p.capabilities]
            return [p.model_dump(mode="json") for p in peers]

        @self.tool(name="bdi__delegate", tags={"bdi:router"})
        async def delegate_tool(
            target_peer_id: str,
            target_tool: str,
            caller_grant: dict[str, Any],
            caller_peer_id: str | None = None,
            arguments: dict[str, Any] | None = None,
            default_callback_tool: str | None = None,
            inject_grant_id_param: str | None = "grant_id",
            inject_grant_param: str | None = None,
            register_grant_on_target: bool = True,
            tenant_id: str | None = None,
            async_dispatch: bool = True,
        ) -> dict[str, Any]:
            """Delegate a task to target_peer_id via an isolated Router Proxy Grant."""
            resolved_caller = self._resolve_verified_peer_id(caller_peer_id, "caller_peer_id")
            resolved_tenant = self._resolve_effective_tenant(tenant_id)
            return await self.delegate(
                caller_peer_id=resolved_caller,
                target_peer_id=target_peer_id,
                target_tool=target_tool,
                caller_grant=caller_grant,
                arguments=arguments,
                default_callback_tool=default_callback_tool,
                inject_grant_id_param=inject_grant_id_param,
                inject_grant_param=inject_grant_param,
                register_grant_on_target=register_grant_on_target,
                tenant_id=resolved_tenant,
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
            sealed_jwe: str | None = None

            if auth_header.lower().startswith("bearer "):
                raw_token = auth_header[7:].strip()
                claims = await self.token_manager.verify_token(
                    raw_token,
                    expected_audience=self.peer_id,
                )
                verified_grant_id = claims.grant_id
                raw_jwe = claims.raw_claims.get("bdi_jwe")
                if isinstance(raw_jwe, str) and raw_jwe:
                    sealed_jwe = raw_jwe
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
                sealed_jwe=sealed_jwe,
            )

        @self.tool(name="bdi__revoke_route", tags={"bdi:router"})
        async def revoke_route_tool(proxy_grant_id: str) -> dict[str, Any]:
            """Cancel and revoke an active mediated route immediately."""
            revoked = await self.revoke_route(proxy_grant_id)
            return {
                "status": "revoked" if revoked else "not_found",
                "proxy_grant_id": proxy_grant_id,
            }

        @self.tool(name="bdi__subscribe", tags={"bdi:router", "bdi:events"})
        async def subscribe_tool(
            topic: str,
            subscriber_grant: dict[str, Any],
            callback_tool: str | None = None,
            subscriber_peer_id: str | None = None,
            publisher_peer_id: str | None = None,
            tenant_id: str | None = None,
            filters: dict[str, Any] | None = None,
            subscription_id: str | None = None,
            ttl_seconds: int | None = None,
        ) -> dict[str, Any]:
            """Subscribe to domain events via a BDI InitiativeGrant (replaces REST webhooks)."""
            resolved_sub = self._resolve_verified_peer_id(subscriber_peer_id, "subscriber_peer_id")
            resolved_tenant = self._resolve_effective_tenant(tenant_id)
            sub = await self.subscribe_event(
                subscriber_peer_id=resolved_sub,
                topic=topic,
                subscriber_grant=subscriber_grant,
                callback_tool=callback_tool,
                publisher_peer_id=publisher_peer_id,
                tenant_id=resolved_tenant,
                filters=filters,
                subscription_id=subscription_id,
                ttl_seconds=ttl_seconds,
            )
            return {"status": "subscribed", **sub.public_summary()}

        @self.tool(name="bdi__unsubscribe", tags={"bdi:router", "bdi:events"})
        async def unsubscribe_tool(subscription_id: str) -> dict[str, Any]:
            """Remove an active BDI event subscription."""
            existing = await self.store.get_subscription(subscription_id)
            if existing is not None and self._caller_resolver is not None:
                authenticated = self._caller_resolver()
                if authenticated and existing.subscriber_peer_id != authenticated:
                    raise RouteForbiddenError(
                        f"Peer '{authenticated}' cannot remove subscription owned by "
                        f"'{existing.subscriber_peer_id}'."
                    )
            removed = await self.unsubscribe_event(subscription_id)
            return {
                "status": "unsubscribed" if removed else "not_found",
                "subscription_id": subscription_id,
            }

        @self.tool(name="bdi__list_subscriptions", tags={"bdi:router", "bdi:events", "leitura"})
        async def list_subscriptions_tool(
            subscriber_peer_id: str | None = None,
            tenant_id: str | None = None,
        ) -> list[dict[str, Any]]:
            """List active BDI event subscriptions (without exposing raw access tokens)."""
            authenticated = self._caller_resolver() if self._caller_resolver is not None else None
            effective_sub = authenticated or subscriber_peer_id
            effective_tenant = self._resolve_effective_tenant(tenant_id)
            subs = await self.store.list_subscriptions(
                subscriber_peer_id=effective_sub,
                tenant_id=effective_tenant,
            )
            return [s.public_summary() for s in subs]

        @self.tool(name="bdi__publish_event", tags={"bdi:router", "bdi:events"})
        async def publish_event_tool(
            topic: str,
            payload: dict[str, Any],
            publisher_peer_id: str | None = None,
            tenant_id: str | None = None,
            correlation_id: str | None = None,
            metadata: dict[str, Any] | None = None,
            async_delivery: bool = True,
        ) -> dict[str, Any]:
            """Publish a domain event to authorized BDI subscribers (fan-out without webhooks)."""
            resolved_pub = self._resolve_verified_peer_id(publisher_peer_id, "publisher_peer_id")
            resolved_tenant = self._resolve_effective_tenant(tenant_id)
            return await self.publish_event(
                publisher_peer_id=resolved_pub,
                topic=topic,
                payload=payload,
                tenant_id=resolved_tenant,
                correlation_id=correlation_id,
                metadata=metadata,
                async_delivery=async_delivery,
            )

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
        inject_grant_param: str | None = None,
        register_grant_on_target: bool = True,
        tenant_id: str | None = None,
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

        proxy_grant_id = f"grant_{uuid4().hex[:16]}"
        expires_at = datetime.now(UTC) + timedelta(seconds=ttl_seconds)

        route = MediatedRouteRecord(
            correlation_id=parsed_caller_grant.correlation_id,
            caller_peer_id=caller_peer_id,
            target_peer_id=target_peer_id,
            target_tool=target_tool,
            proxy_grant_id=proxy_grant_id,
            caller_grant=parsed_caller_grant,
            default_callback_tool=chosen_cb_tool,
            tenant_id=tenant_id,
            expires_at=expires_at,
        )

        extra_claims: dict[str, Any] | None = None
        if self.stateless_jwe:
            extra_claims = {"bdi_jwe": self.route_sealer.seal_route(route)}

        proxy_grant = await self.issue_grant(
            allowed_scopes=["bdi__router_callback"],
            subject_peer_id=target_peer_id,
            ttl_seconds=ttl_seconds,
            correlation_id=parsed_caller_grant.correlation_id,
            max_depth=0,
            single_use=parsed_caller_grant.single_use,
            grant_id=proxy_grant_id,
            extra_claims=extra_claims,
            metadata={
                "delegated_by": self.peer_id,
                "target_tool": target_tool,
                "tenant_id": tenant_id,
                "stateless_jwe": self.stateless_jwe,
                "expected_payload_schema": parsed_caller_grant.expected_output_schema,
            },
        )

        await self.store.save_route(route)

        call_args = dict(arguments or {})
        if inject_grant_id_param:
            call_args[inject_grant_id_param] = proxy_grant.grant_id
        if inject_grant_param:
            call_args[inject_grant_param] = proxy_grant.model_dump(mode="json")

        self._record_audit(
            "route_accepted",
            route_id=route.route_id,
            task_id=route.task_id,
            correlation_id=route.correlation_id,
            caller=caller_peer_id,
            target=target_peer_id,
            tool=target_tool,
            tenant_id=tenant_id,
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
                    register_grant_on_target=register_grant_on_target,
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
                register_grant_on_target=register_grant_on_target,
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

    def _build_peer_outbound_headers(
        self,
        *,
        caller_peer_id: str,
        target_peer_id: str,
        tenant_id: str | None,
        correlation_id: str,
    ) -> dict[str, str]:
        headers: dict[str, str] = {
            "X-BDI-Correlation-ID": correlation_id,
            "X-Correlation-Id": correlation_id,
            "X-BDI-Caller-Peer-ID": self.peer_id,
        }
        if tenant_id:
            headers["X-Tenant-Id"] = tenant_id
        if self._outbound_headers_resolver is not None:
            extra = self._outbound_headers_resolver(
                caller_peer_id,
                target_peer_id,
                tenant_id,
                correlation_id,
            )
            headers.update(extra)
        return headers

    async def _dispatch_to_target(
        self,
        *,
        target_endpoint: str,
        proxy_grant: InitiativeGrant,
        target_tool: str,
        call_args: dict[str, Any],
        route: MediatedRouteRecord,
        register_grant_on_target: bool = True,
    ) -> Any:
        try:
            headers = self._build_peer_outbound_headers(
                caller_peer_id=route.caller_peer_id,
                target_peer_id=route.target_peer_id,
                tenant_id=route.tenant_id,
                correlation_id=route.correlation_id,
            )
            transport = self._build_http_transport(
                url=target_endpoint,
                headers=headers,
            )
            async with Client(transport) as target_client:
                if register_grant_on_target:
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
                    tenant_id=route.tenant_id,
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
        sealed_jwe: str | None = None,
    ) -> dict[str, Any]:
        """Validate a worker's reverse callback and relay it to the originating caller."""
        if await self.store.is_revoked(proxy_grant_id):
            raise GrantRevokedError(f"Route for grant '{proxy_grant_id}' was revoked.")

        route = await self.store.get_route_by_proxy_grant(proxy_grant_id)
        if route is None and sealed_jwe and self.stateless_jwe:
            route = self.route_sealer.unseal_route(
                sealed_jwe,
                expected_proxy_grant_id=proxy_grant_id,
            )

        if route is None:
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
            "X-Correlation-Id": route.correlation_id,
            "X-BDI-Caller-Peer-ID": self.peer_id,
        }
        if route.tenant_id:
            headers["X-Tenant-Id"] = route.tenant_id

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
            tenant_id=route.tenant_id,
            callback_tool=target_cb_tool,
        )

        return {
            "status": "relayed",
            "task_id": route.task_id,
            "correlation_id": route.correlation_id,
            "caller_response": caller_res.data,
        }

    async def subscribe_event(
        self,
        *,
        subscriber_peer_id: str,
        topic: str,
        subscriber_grant: InitiativeGrant | dict[str, Any],
        callback_tool: str | None = None,
        publisher_peer_id: str | None = None,
        tenant_id: str | None = None,
        filters: dict[str, Any] | None = None,
        subscription_id: str | None = None,
        ttl_seconds: int | None = None,
    ) -> EventSubscriptionRecord:
        """Register a declarative BDI event subscription authorized by RoutePolicy."""
        if publisher_peer_id and publisher_peer_id != "*":
            if not await self.policy.is_allowed(
                subscriber_peer_id,
                publisher_peer_id,
                f"subscribe:{topic}",
            ):
                self._record_audit(
                    "subscription_denied",
                    subscriber=subscriber_peer_id,
                    publisher=publisher_peer_id,
                    topic=topic,
                )
                raise RouteForbiddenError(
                    f"Router policy denied '{subscriber_peer_id}' subscribing to "
                    f"'{publisher_peer_id}' topic '{topic}'."
                )

        parsed_grant = (
            subscriber_grant
            if isinstance(subscriber_grant, InitiativeGrant)
            else InitiativeGrant.model_validate(subscriber_grant)
        )
        if parsed_grant.is_expired():
            raise GrantExpiredError(f"Subscriber grant '{parsed_grant.grant_id}' is expired.")

        chosen_cb = callback_tool or parsed_grant.allowed_scopes[0]
        if "*" not in parsed_grant.allowed_scopes and chosen_cb not in parsed_grant.allowed_scopes:
            raise ScopeViolationError(
                f"callback_tool '{chosen_cb}' is not authorized by subscriber_grant "
                f"(allowed_scopes={parsed_grant.allowed_scopes})."
            )

        now = datetime.now(UTC)
        if ttl_seconds is not None:
            if ttl_seconds <= 0:
                raise ValueError("ttl_seconds must be positive.")
            expires_at = min(now + timedelta(seconds=ttl_seconds), parsed_grant.expires_at)
        else:
            expires_at = parsed_grant.expires_at

        record = EventSubscriptionRecord(
            subscription_id=subscription_id or f"sub_{uuid4().hex[:16]}",
            topic=topic,
            subscriber_peer_id=subscriber_peer_id,
            publisher_peer_id=publisher_peer_id,
            tenant_id=tenant_id,
            callback_tool=chosen_cb,
            subscriber_grant=parsed_grant,
            filters=dict(filters or {}),
            created_at=now,
            expires_at=expires_at,
        )
        await self.store.save_subscription(record)
        self._record_audit(
            "subscription_created",
            subscription_id=record.subscription_id,
            subscriber=subscriber_peer_id,
            publisher=publisher_peer_id,
            topic=topic,
            tenant_id=tenant_id,
            callback_tool=chosen_cb,
        )
        return record

    async def unsubscribe_event(self, subscription_id: str) -> bool:
        """Delete an active BDI event subscription."""
        removed = await self.store.delete_subscription(subscription_id)
        if removed:
            self._record_audit("subscription_deleted", subscription_id=subscription_id)
        return removed

    async def publish_event(
        self,
        *,
        publisher_peer_id: str,
        topic: str,
        payload: dict[str, Any],
        tenant_id: str | None = None,
        correlation_id: str | None = None,
        metadata: dict[str, Any] | None = None,
        async_delivery: bool = True,
    ) -> dict[str, Any]:
        """Fan out a domain event to all matching, policy-authorized BDI subscribers."""
        event_id = f"evt_{uuid4().hex[:16]}"
        corr_id = correlation_id or f"corr_{uuid4().hex[:16]}"
        candidates = await self.store.list_subscriptions(tenant_id=tenant_id)

        matched: list[EventSubscriptionRecord] = []
        for sub in candidates:
            if not sub.matches_event(
                topic=topic,
                publisher_peer_id=publisher_peer_id,
                tenant_id=tenant_id,
                payload=payload,
                metadata=metadata,
            ):
                continue
            if not await self.policy.is_allowed(
                sub.subscriber_peer_id,
                publisher_peer_id,
                f"subscribe:{topic}",
            ):
                continue
            matched.append(sub)

        self._record_audit(
            "event_published",
            event_id=event_id,
            correlation_id=corr_id,
            publisher=publisher_peer_id,
            topic=topic,
            tenant_id=tenant_id,
            matched_count=len(matched),
        )

        if async_delivery:
            for sub in matched:
                task = asyncio.create_task(
                    self._deliver_event_to_subscriber(
                        sub=sub,
                        event_id=event_id,
                        topic=topic,
                        publisher_peer_id=publisher_peer_id,
                        tenant_id=tenant_id,
                        correlation_id=corr_id,
                        payload=payload,
                    )
                )
                self._background_tasks.add(task)
                task.add_done_callback(self._background_tasks.discard)
            return {
                "status": "published",
                "event_id": event_id,
                "correlation_id": corr_id,
                "topic": topic,
                "matched_subscribers": len(matched),
            }

        deliveries: list[dict[str, Any]] = []
        for sub in matched:
            res = await self._deliver_event_to_subscriber(
                sub=sub,
                event_id=event_id,
                topic=topic,
                publisher_peer_id=publisher_peer_id,
                tenant_id=tenant_id,
                correlation_id=corr_id,
                payload=payload,
                raise_on_error=False,
            )
            deliveries.append(res)

        return {
            "status": "published",
            "event_id": event_id,
            "correlation_id": corr_id,
            "topic": topic,
            "matched_subscribers": len(matched),
            "deliveries": deliveries,
        }

    async def _deliver_event_to_subscriber(
        self,
        *,
        sub: EventSubscriptionRecord,
        event_id: str,
        topic: str,
        publisher_peer_id: str,
        tenant_id: str | None,
        correlation_id: str,
        payload: dict[str, Any],
        raise_on_error: bool = False,
    ) -> dict[str, Any]:
        grant = sub.subscriber_grant
        try:
            if grant.is_expired():
                await self.store.delete_subscription(sub.subscription_id)
                raise GrantExpiredError(f"Subscription grant '{grant.grant_id}' expired.")

            grant.validate_payload_contract(payload)

            headers = {
                "Authorization": f"Bearer {grant.access_token}",
                "X-BDI-Grant-ID": grant.grant_id,
                "X-BDI-Correlation-ID": correlation_id,
                "X-Correlation-Id": correlation_id,
                "X-BDI-Caller-Peer-ID": self.peer_id,
                "X-BDI-Event-ID": event_id,
                "X-BDI-Event-Topic": topic,
                "X-BDI-Event-Publisher": publisher_peer_id,
            }
            effective_tenant = tenant_id or sub.tenant_id
            if effective_tenant:
                headers["X-Tenant-Id"] = effective_tenant

            transport = self._build_http_transport(
                url=str(grant.callback_uri),
                headers=headers,
            )
            async with Client(transport) as sub_client:
                res = await sub_client.call_tool(sub.callback_tool, payload)

            if grant.single_use:
                await self.store.delete_subscription(sub.subscription_id)

            self._record_audit(
                "event_delivered",
                event_id=event_id,
                subscription_id=sub.subscription_id,
                correlation_id=correlation_id,
                publisher=publisher_peer_id,
                subscriber=sub.subscriber_peer_id,
                topic=topic,
                tenant_id=effective_tenant,
                callback_tool=sub.callback_tool,
            )
            return {
                "subscription_id": sub.subscription_id,
                "subscriber_peer_id": sub.subscriber_peer_id,
                "status": "delivered",
                "response": res.data,
            }
        except Exception as exc:
            logger.exception(
                "Failed delivering event %s (%s) to subscription %s",
                event_id,
                topic,
                sub.subscription_id,
            )
            self._record_audit(
                "event_delivery_failed",
                event_id=event_id,
                subscription_id=sub.subscription_id,
                correlation_id=correlation_id,
                publisher=publisher_peer_id,
                subscriber=sub.subscriber_peer_id,
                topic=topic,
                error=str(exc),
            )
            if raise_on_error:
                raise
            return {
                "subscription_id": sub.subscription_id,
                "subscriber_peer_id": sub.subscriber_peer_id,
                "status": "failed",
                "error": str(exc),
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
                    headers = self._build_peer_outbound_headers(
                        caller_peer_id=route.caller_peer_id,
                        target_peer_id=route.target_peer_id,
                        tenant_id=route.tenant_id,
                        correlation_id=route.correlation_id,
                    )
                    transport = self._build_http_transport(
                        url=str(target_peer.mcp_endpoint),
                        headers=headers,
                    )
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
