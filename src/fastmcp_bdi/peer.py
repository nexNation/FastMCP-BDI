"""Core FastMCPBDI peer class extending FastMCP 4.2+ with symmetric session initiative."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlparse
from uuid import uuid4

from fastmcp import Client, FastMCP
from fastmcp.client.transports import StreamableHttpTransport
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from fastmcp_bdi.protocol.errors import (
    DepthExceededError,
    GrantExpiredError,
    GrantNotFoundError,
    GrantRevokedError,
    ScopeViolationError,
)
from fastmcp_bdi.protocol.grants import InitiativeGrant, PeerCard
from fastmcp_bdi.protocol.handshake import build_experimental_capabilities
from fastmcp_bdi.security.jwt_manager import BDITokenManager
from fastmcp_bdi.security.oauth_guard import BDIScopeGuardMiddleware, BDITokenVerifier
from fastmcp_bdi.store.base import GrantStore
from fastmcp_bdi.store.memory import MemoryGrantStore


class FastMCPBDI(FastMCP):
    """FastMCP 4.2+ subclass enabling Bidirectional Initiative (MCP-BDI/1.0).

    Every `FastMCPBDI` node acts simultaneously as:
    - An MCP Server exposing tools, `/.well-known/mcp-bdi.json` discovery, and zero-trust
      OAuth/JWT scope enforcement on incoming reverse calls.
    - An autonomous dynamic MCP Client capable of initiating new authenticated sessions
      against peers (or a `BDIRouter`) whenever async jobs or events complete.
    """

    def __init__(
        self,
        name: str,
        *,
        peer_id: str,
        public_uri: str,
        store: GrantStore | None = None,
        token_manager: BDITokenManager | None = None,
        require_auth: bool = False,
        httpx_client_factory: Callable[..., Any] | None = None,
        **kwargs: Any,
    ) -> None:
        self.peer_id = peer_id
        self.public_uri = public_uri.rstrip("/")
        self.store: GrantStore = store or MemoryGrantStore()
        self.token_manager: BDITokenManager = token_manager or BDITokenManager(
            expected_audience=peer_id
        )
        if self.token_manager.expected_audience is None:
            self.token_manager.expected_audience = peer_id

        self.require_auth = require_auth
        self._httpx_client_factory = httpx_client_factory
        self._callback_tool_names: set[str] = set()

        exp_caps = dict(kwargs.pop("experimental_capabilities", None) or {})
        exp_caps.update(build_experimental_capabilities(peer_id, self.public_uri))

        middlewares = list(kwargs.pop("middleware", None) or [])
        self._scope_guard = BDIScopeGuardMiddleware(
            peer_id=peer_id,
            token_manager=self.token_manager,
            store=self.store,
            require_auth=require_auth,
        )
        middlewares.insert(0, self._scope_guard)

        auth_provider = kwargs.pop("auth", None)
        if auth_provider is None and require_auth:
            auth_provider = BDITokenVerifier(
                self.token_manager,
                self.store,
                peer_id=peer_id,
                base_url=self._origin_url(),
            )

        super().__init__(
            name=name,
            auth=auth_provider,
            middleware=middlewares,
            experimental_capabilities=exp_caps,
            **kwargs,
        )

        self._register_well_known_routes()
        self._register_bdi_primitives()

    def _origin_url(self) -> str:
        parsed = urlparse(self.public_uri)
        return f"{parsed.scheme}://{parsed.netloc}"

    def callback_tool(
        self,
        name_or_fn: str | Callable[..., Any] | None = None,
        **kwargs: Any,
    ) -> Any:
        """Decorator marking an MCP tool as an authorized reverse-initiative callback target."""
        tags = set(kwargs.pop("tags", None) or [])
        tags.add("bdi:callback")
        kwargs["tags"] = tags

        if callable(name_or_fn):
            fn = name_or_fn
            tool_name = kwargs.get("name") or fn.__name__
            self._callback_tool_names.add(tool_name)
            return self.tool(fn, **kwargs)

        def decorator(fn: Callable[..., Any]) -> Any:
            explicit_name = name_or_fn if isinstance(name_or_fn, str) else kwargs.get("name")
            resolved_name = explicit_name or fn.__name__
            self._callback_tool_names.add(resolved_name)
            if isinstance(name_or_fn, str):
                return self.tool(name_or_fn, **kwargs)(fn)
            return self.tool(**kwargs)(fn)

        return decorator

    def build_peer_card(self) -> PeerCard:
        """Construct the public PeerCard discovery document for this node."""
        jwks = self.token_manager.export_jwks()
        jwks_uri = f"{self._origin_url()}/.well-known/jwks.json" if jwks.get("keys") else None
        return PeerCard(
            peer_id=self.peer_id,
            name=self.name or self.peer_id,
            mcp_endpoint=self.public_uri,  # type: ignore[arg-type]
            supports_reverse_init=True,
            supports_handshake_grant=True,
            auth_algorithms=[self.token_manager.algorithm],
            jwks_uri=jwks_uri,  # type: ignore[arg-type]
            callback_tools=sorted(self._callback_tool_names),
        )

    def _register_well_known_routes(self) -> None:
        @self.custom_route("/.well-known/mcp-bdi.json", methods=["GET"], include_in_schema=False)
        async def well_known_bdi(_request: Request) -> Response:
            card = self.build_peer_card()
            return JSONResponse(card.model_dump(mode="json", exclude_none=True))

        @self.custom_route("/.well-known/jwks.json", methods=["GET"], include_in_schema=False)
        async def well_known_jwks(_request: Request) -> Response:
            return JSONResponse(self.token_manager.export_jwks())

    def _register_bdi_primitives(self) -> None:
        @self.tool(name="bdi__register_grant", tags={"bdi:protocol"})
        async def register_grant(grant: dict[str, Any]) -> dict[str, Any]:
            """Register an inbound InitiativeGrant allowing this node to initiate reverse calls."""
            parsed = InitiativeGrant.model_validate(grant)
            if parsed.subject_peer_id and parsed.subject_peer_id != self.peer_id:
                raise ScopeViolationError(
                    f"Grant '{parsed.grant_id}' is bound to subject '{parsed.subject_peer_id}', "
                    f"not '{self.peer_id}'."
                )
            if parsed.is_expired():
                raise GrantExpiredError(f"Grant '{parsed.grant_id}' is already expired.")
            if await self.store.is_revoked(parsed.grant_id):
                raise GrantRevokedError(f"Grant '{parsed.grant_id}' has been revoked.")

            await self.store.save_inbound_grant(parsed)
            return {
                "status": "registered",
                "grant_id": parsed.grant_id,
                "correlation_id": parsed.correlation_id,
                "ttl_remaining_seconds": parsed.ttl_remaining_seconds(),
            }

        @self.tool(name="bdi__revoke_grant", tags={"bdi:protocol"})
        async def revoke_grant(grant_id: str) -> dict[str, Any]:
            """Revoke a grant early before its TTL expires."""
            existed = await self.store.revoke_grant(grant_id)
            return {
                "status": "revoked" if existed else "recorded_revocation",
                "grant_id": grant_id,
            }

        @self.tool(name="bdi__grant_status", tags={"bdi:protocol"})
        async def grant_status(grant_id: str) -> dict[str, Any]:
            """Inspect remaining TTL and status of an inbound or issued grant."""
            if await self.store.is_revoked(grant_id):
                return {"grant_id": grant_id, "status": "revoked", "ttl_remaining_seconds": 0}

            grant = await self.store.get_inbound_grant(grant_id)
            role = "inbound"
            if grant is None:
                grant = await self.store.get_issued_grant(grant_id)
                role = "issued"

            if grant is None:
                return {"grant_id": grant_id, "status": "not_found", "ttl_remaining_seconds": 0}

            return {
                "grant_id": grant_id,
                "status": "active",
                "role": role,
                "correlation_id": grant.correlation_id,
                "ttl_remaining_seconds": grant.ttl_remaining_seconds(),
                "allowed_scopes": grant.allowed_scopes,
            }

    async def issue_grant(
        self,
        allowed_scopes: list[str],
        *,
        subject_peer_id: str | None = None,
        ttl_seconds: int = 3600,
        correlation_id: str | None = None,
        max_depth: int = 0,
        single_use: bool = False,
        expected_output_schema: dict[str, Any] | None = None,
        callback_uri: str | None = None,
        metadata: dict[str, Any] | None = None,
        grant_id: str | None = None,
        extra_claims: dict[str, Any] | None = None,
    ) -> InitiativeGrant:
        """Issue and persist a signed InitiativeGrant authorizing a peer to call back this node."""
        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be positive.")
        if not allowed_scopes:
            raise ValueError("allowed_scopes must contain at least one tool name.")

        now = datetime.now(UTC)
        expires_at = now + timedelta(seconds=ttl_seconds)
        resolved_grant_id = grant_id or f"grant_{uuid4().hex[:16]}"
        corr_id = correlation_id or f"corr_{uuid4().hex[:16]}"

        token = self.token_manager.sign_grant_token(
            grant_id=resolved_grant_id,
            issuer_peer_id=self.peer_id,
            subject_peer_id=subject_peer_id,
            audience=self.peer_id,
            allowed_scopes=allowed_scopes,
            issued_at=now,
            expires_at=expires_at,
            correlation_id=corr_id,
            max_depth=max_depth,
            current_depth=0,
            single_use=single_use,
            extra_claims=extra_claims,
        )

        grant = InitiativeGrant(
            grant_id=resolved_grant_id,
            correlation_id=corr_id,
            issuer_peer_id=self.peer_id,
            subject_peer_id=subject_peer_id,
            callback_uri=callback_uri or self.public_uri,  # type: ignore[arg-type]
            access_token=token,
            allowed_scopes=allowed_scopes,
            issued_at=now,
            expires_at=expires_at,
            max_depth=max_depth,
            current_depth=0,
            single_use=single_use,
            expected_output_schema=expected_output_schema,
            metadata=metadata or {},
        )
        await self.store.save_issued_grant(grant)
        return grant

    async def register_inbound_grant(
        self,
        grant: InitiativeGrant | dict[str, Any],
    ) -> InitiativeGrant:
        """Programmatically validate and store an inbound InitiativeGrant on this node."""
        parsed = (
            grant if isinstance(grant, InitiativeGrant) else InitiativeGrant.model_validate(grant)
        )
        if parsed.subject_peer_id and parsed.subject_peer_id != self.peer_id:
            raise ScopeViolationError(
                f"Grant '{parsed.grant_id}' is bound to subject '{parsed.subject_peer_id}', "
                f"not '{self.peer_id}'."
            )
        if parsed.is_expired():
            raise GrantExpiredError(f"Grant '{parsed.grant_id}' is already expired.")
        if await self.store.is_revoked(parsed.grant_id):
            raise GrantRevokedError(f"Grant '{parsed.grant_id}' has been revoked.")
        await self.store.save_inbound_grant(parsed)
        return parsed

    async def subdelegate_grant(
        self,
        parent_grant_id: str,
        *,
        subject_peer_id: str | None = None,
        allowed_scopes: list[str] | None = None,
        ttl_seconds: int | None = None,
        token_issuer: BDITokenManager | None = None,
    ) -> InitiativeGrant:
        """Create a child grant for chained delegation while enforcing max_depth anti-transitivity.

        If `token_issuer` is None (default when forwarding a bearer grant or when this node acts
        as an intermediate proxy with shared signing authority), the child grant narrows scopes,
        increments `current_depth`, and caps `expires_at <= parent.expires_at`.
        """
        parent = await self.store.get_inbound_grant(parent_grant_id)
        if parent is None:
            raise GrantNotFoundError(f"Parent grant '{parent_grant_id}' not found.")
        if parent.is_expired():
            await self.store.delete_inbound_grant(parent_grant_id)
            raise GrantExpiredError(f"Parent grant '{parent_grant_id}' has expired.")
        if not parent.can_subdelegate():
            raise DepthExceededError(
                f"Grant '{parent_grant_id}' forbids sub-delegation "
                f"(current_depth={parent.current_depth}, max_depth={parent.max_depth})."
            )

        requested_scopes = allowed_scopes or list(parent.allowed_scopes)
        if not set(requested_scopes).issubset(set(parent.allowed_scopes)):
            raise ScopeViolationError(
                f"Sub-delegated scopes {requested_scopes} must be a subset of parent "
                f"allowed_scopes {parent.allowed_scopes}."
            )

        now = datetime.now(UTC)
        if ttl_seconds is not None:
            candidate_exp = now + timedelta(seconds=ttl_seconds)
            expires_at = min(candidate_exp, parent.expires_at)
        else:
            expires_at = parent.expires_at

        next_depth = parent.current_depth + 1
        if token_issuer is not None:
            new_grant_id = f"grant_{uuid4().hex[:16]}"
            new_token = token_issuer.sign_grant_token(
                grant_id=new_grant_id,
                issuer_peer_id=parent.issuer_peer_id,
                subject_peer_id=subject_peer_id,
                audience=parent.issuer_peer_id,
                allowed_scopes=requested_scopes,
                issued_at=now,
                expires_at=expires_at,
                correlation_id=parent.correlation_id,
                max_depth=parent.max_depth,
                current_depth=next_depth,
            )
        else:
            new_grant_id = parent.grant_id
            new_token = parent.access_token

        return InitiativeGrant(
            grant_id=new_grant_id,
            correlation_id=parent.correlation_id,
            issuer_peer_id=parent.issuer_peer_id,
            subject_peer_id=subject_peer_id,
            callback_uri=parent.callback_uri,
            access_token=new_token,
            allowed_scopes=requested_scopes,
            issued_at=now,
            expires_at=expires_at,
            max_depth=parent.max_depth,
            current_depth=next_depth,
            single_use=parent.single_use,
            expected_output_schema=parent.expected_output_schema,
            metadata=dict(parent.metadata),
        )

    async def revoke_issued_grant(
        self,
        grant_id: str,
        *,
        remote_peer_uri: str | None = None,
    ) -> bool:
        """Revoke an issued grant locally and optionally notify the remote peer."""
        existed = await self.store.revoke_grant(grant_id)
        if remote_peer_uri:
            transport = self._build_http_transport(url=remote_peer_uri)
            async with Client(transport) as client:
                await client.call_tool("bdi__revoke_grant", {"grant_id": grant_id})
        return existed

    def _build_http_transport(
        self,
        *,
        url: str,
        headers: dict[str, str] | None = None,
    ) -> StreamableHttpTransport:
        kwargs: dict[str, Any] = {
            "url": url,
            "headers": headers,
        }
        if self._httpx_client_factory is not None:
            kwargs["httpx_client_factory"] = self._httpx_client_factory
        return StreamableHttpTransport(**kwargs)

    async def initiate_reverse_call(
        self,
        grant_id: str,
        target_tool: str,
        arguments: dict[str, Any] | None = None,
        *,
        unwrap: bool = True,
    ) -> Any:
        """Invert session initiative: open a new authenticated MCP session using a stored Grant."""
        if await self.store.is_revoked(grant_id):
            raise GrantRevokedError(f"Grant '{grant_id}' has been revoked.")

        grant = await self.store.get_inbound_grant(grant_id)
        if grant is None:
            raise GrantNotFoundError(f"No active inbound grant found for '{grant_id}'.")

        if grant.is_expired():
            await self.store.delete_inbound_grant(grant_id)
            raise GrantExpiredError(f"Grant '{grant_id}' TTL has expired.")

        if "*" not in grant.allowed_scopes and target_tool not in grant.allowed_scopes:
            raise ScopeViolationError(
                f"Tool '{target_tool}' is not authorized by grant '{grant_id}' "
                f"(allowed_scopes={grant.allowed_scopes})."
            )

        payload = arguments or {}
        # Validate expected_output_schema before making the network request!
        grant.validate_payload_contract(payload)

        headers = {
            "Authorization": f"Bearer {grant.access_token}",
            "X-BDI-Grant-ID": grant.grant_id,
            "X-BDI-Correlation-ID": grant.correlation_id,
            "X-BDI-Caller-Peer-ID": self.peer_id,
        }
        transport = self._build_http_transport(
            url=str(grant.callback_uri),
            headers=headers,
        )

        async with Client(transport) as reverse_client:
            result = await reverse_client.call_tool(target_tool, payload)

        if grant.single_use:
            await self.store.delete_inbound_grant(grant_id)

        return result.data if unwrap else result
