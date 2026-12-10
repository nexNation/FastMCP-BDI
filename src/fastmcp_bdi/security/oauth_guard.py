"""Zero-trust OAuth/JWT enforcement and FastMCP Middleware for BDI dynamic scopes."""

from __future__ import annotations

from collections.abc import Sequence

import mcp.types as mt
from fastmcp.server.auth import AccessToken, TokenVerifier
from fastmcp.server.dependencies import get_access_token, get_http_headers
from fastmcp.server.middleware import CallNext, Middleware, MiddlewareContext
from fastmcp.tools import Tool, ToolResult
from mcp.shared.exceptions import MCPError

from fastmcp_bdi.protocol.errors import (
    BDIError,
    GrantRevokedError,
    InvalidTokenError,
    ScopeViolationError,
)
from fastmcp_bdi.protocol.handshake import extract_handshake_capability
from fastmcp_bdi.security.jwt_manager import BDITokenManager, VerifiedGrantClaims
from fastmcp_bdi.store.base import GrantStore


def _mcp_bdi_error(code: int, error_type: str, message: str) -> MCPError:
    return MCPError(
        code=code,
        message=f"[{code} {error_type}] {message}",
        data={"error_type": error_type},
    )


class BDITokenVerifier(TokenVerifier):
    """FastMCP AuthProvider/TokenVerifier adapter backed by BDITokenManager + GrantStore.

    Use this as `auth=BDITokenVerifier(...)` (or set `require_auth=True` on `FastMCPBDI`)
    when *all* HTTP connections to the node must carry a valid Bearer token.
    """

    def __init__(
        self,
        token_manager: BDITokenManager,
        store: GrantStore,
        *,
        peer_id: str,
        base_url: str | None = None,
        required_scopes: list[str] | None = None,
    ) -> None:
        super().__init__(base_url=base_url, required_scopes=required_scopes)
        self.token_manager = token_manager
        self.store = store
        self.peer_id = peer_id

    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            claims = await self.token_manager.verify_token(
                token,
                expected_audience=self.peer_id,
            )
            if claims.grant_id and await self.store.is_revoked(claims.grant_id):
                return None
        except BDIError:
            return None

        return AccessToken(
            token=token,
            client_id=claims.subject or claims.issuer or "bdi-peer",
            scopes=claims.scopes,
            expires_at=int(claims.expires_at.timestamp()),
            subject=claims.subject,
            claims=claims.raw_claims,
        )


class BDIScopeGuardMiddleware(Middleware):
    """FastMCP 4.2 Middleware enforcing BDI handshake grants, dynamic tool visibility, and scopes.

    Key responsibilities:
    1. `on_initialize`: Captures inline `InitiativeGrant` passed under
       `capabilities.experimental["mcp.bdi"]` (with graceful degradation for standard clients).
    2. `on_list_tools`: When a request carries a BDI Grant Bearer token, dynamically filters
       `tools/list` to ONLY the tools authorized in `allowed_scopes` (Least Privilege).
    3. `on_call_tool`: Validates JWT signature, TTL, audience, revocation, single-use status,
       allowed_scopes, and expected_output_schema before allowing tool execution.
    """

    def __init__(
        self,
        *,
        peer_id: str,
        token_manager: BDITokenManager,
        store: GrantStore,
        require_auth: bool = False,
    ) -> None:
        self.peer_id = peer_id
        self.token_manager = token_manager
        self.store = store
        self.require_auth = require_auth

    def _extract_raw_bearer(self) -> tuple[str | None, dict[str, str]]:
        headers = get_http_headers(
            include={
                "authorization",
                "x-bdi-grant-id",
                "x-bdi-correlation-id",
                "x-bdi-caller-peer-id",
            }
        )
        auth_header = headers.get("authorization", "")
        if auth_header.lower().startswith("bearer "):
            token = auth_header[7:].strip()
            return (token or None), headers

        # Also check FastMCP's AccessToken context if HTTP headers are absent
        acc = get_access_token()
        if acc is not None and acc.token:
            return acc.token, headers

        return None, headers

    async def _resolve_bdi_claims(self) -> tuple[VerifiedGrantClaims | None, dict[str, str]]:
        token, headers = self._extract_raw_bearer()
        has_bdi_header = "x-bdi-grant-id" in headers
        acc = get_access_token()

        # Coexist cleanly with upstream FastMCP AuthProvider/TokenVerifier authenticating
        # non-BDI opaque platform tokens (where acc is populated without BDI grant claims).
        if (
            acc is not None
            and not has_bdi_header
            and not acc.claims.get("bdi")
            and not acc.claims.get("jti")
        ):
            return None, headers

        if not token:
            if self.require_auth or has_bdi_header:
                raise _mcp_bdi_error(
                    InvalidTokenError.code,
                    InvalidTokenError.error_type,
                    "Missing Authorization Bearer token.",
                )
            return None, headers

        # Allow opaque non-JWT platform tokens validated by outer FastAPI/ASGI middlewares
        # when BDI headers are absent and strict BDI-only auth is not enforced.
        if (
            not self.require_auth
            and not has_bdi_header
            and self.token_manager._external_verifier is None
            and token.count(".") != 2
        ):
            return None, headers

        try:
            claims = await self.token_manager.verify_token(
                token,
                expected_audience=self.peer_id,
            )
        except BDIError as exc:
            raise _mcp_bdi_error(exc.code, exc.error_type, exc.message) from exc

        header_grant_id = headers.get("x-bdi-grant-id")
        if header_grant_id and claims.grant_id and header_grant_id != claims.grant_id:
            raise _mcp_bdi_error(
                InvalidTokenError.code,
                InvalidTokenError.error_type,
                "X-BDI-Grant-ID header does not match token jti claim.",
            )

        if claims.grant_id and await self.store.is_revoked(claims.grant_id):
            raise _mcp_bdi_error(
                GrantRevokedError.code,
                GrantRevokedError.error_type,
                f"Grant '{claims.grant_id}' has been revoked or already consumed.",
            )

        return claims, headers

    async def on_initialize(
        self,
        context: MiddlewareContext[mt.InitializeRequest],
        call_next: CallNext[mt.InitializeRequest, mt.InitializeResult | None],
    ) -> mt.InitializeResult | None:
        params = getattr(context.message, "params", None)
        capabilities = getattr(params, "capabilities", None)
        experimental = getattr(capabilities, "experimental", None)

        bdi_cap = extract_handshake_capability(experimental)
        if bdi_cap is not None and bdi_cap.grant is not None:
            if not bdi_cap.grant.is_expired():
                await self.store.save_inbound_grant(bdi_cap.grant)

        return await call_next(context)

    async def on_list_tools(
        self,
        context: MiddlewareContext[mt.ListToolsRequest],
        call_next: CallNext[mt.ListToolsRequest, Sequence[Tool]],
    ) -> Sequence[Tool]:
        claims, _ = await self._resolve_bdi_claims()
        tools = await call_next(context)

        if claims is None or not claims.is_bdi_grant:
            return tools

        if "*" in claims.scopes:
            return tools

        allowed = set(claims.scopes)
        return [tool for tool in tools if tool.name in allowed]

    async def on_call_tool(
        self,
        context: MiddlewareContext[mt.CallToolRequestParams],
        call_next: CallNext[mt.CallToolRequestParams, ToolResult],
    ) -> ToolResult:
        claims, _ = await self._resolve_bdi_claims()
        tool_name = context.message.name
        arguments = dict(context.message.arguments or {})

        if claims is not None and claims.is_bdi_grant:
            if "*" not in claims.scopes and tool_name not in claims.scopes:
                raise _mcp_bdi_error(
                    ScopeViolationError.code,
                    ScopeViolationError.error_type,
                    f"Tool '{tool_name}' is not permitted by grant '{claims.grant_id}' "
                    f"(allowed_scopes={claims.scopes}).",
                )

            # Enforce server-side expected_output_schema if this node issued the grant
            issued_grant = await self.store.get_issued_grant(claims.grant_id)
            if issued_grant is not None:
                try:
                    issued_grant.validate_payload_contract(arguments)
                except BDIError as exc:
                    raise _mcp_bdi_error(exc.code, exc.error_type, exc.message) from exc

            # Atomic single_use check & consumption (enforced from signed JWT claim too!)
            if claims.grant_id:
                rem_ttl = max(1, int((claims.expires_at - claims.issued_at).total_seconds()))
                allowed_to_proceed = await self.store.consume_if_single_use(
                    claims.grant_id,
                    force_single_use=claims.single_use,
                    ttl_seconds=rem_ttl,
                )
                if not allowed_to_proceed:
                    raise _mcp_bdi_error(
                        GrantRevokedError.code,
                        GrantRevokedError.error_type,
                        f"Single-use grant '{claims.grant_id}' was already consumed.",
                    )

        return await call_next(context)
