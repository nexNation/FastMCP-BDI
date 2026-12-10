"""Framework-independent ASGI JSON-RPC perimeter guard for MCP-BDI/1.0.

Provides transport-level Zero-Trust BDI Grant enforcement (`tools/call` scope check,
JWT verification, `X-BDI-Grant-ID` binding, revocation, and `single_use` consumption)
purely at the ASGI HTTP/JSON-RPC boundary — zero coupling to FastMCP internal Middleware APIs.
Works with FastMCP, Anthropic's official `mcp` Python SDK, Starlette, or FastAPI.
"""

from __future__ import annotations

import json
from typing import Any

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from fastmcp_bdi.protocol.errors import (
    BDIError,
    GrantRevokedError,
    InvalidTokenError,
    ScopeViolationError,
)
from fastmcp_bdi.security.jwt_manager import BDITokenManager
from fastmcp_bdi.store.base import GrantStore


def _jsonrpc_error_response(
    req_id: Any,
    code: int,
    error_type: str,
    message: str,
    status_code: int = 200,
) -> JSONResponse:
    return JSONResponse(
        {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {
                "code": code,
                "message": f"[{code} {error_type}] {message}",
                "data": {"error_type": error_type},
            },
        },
        status_code=status_code,
    )


class BDIASGIMiddleware:
    """Pure ASGI middleware enforcing BDI OAuth/JWT Grant scopes on JSON-RPC `tools/call`."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        peer_id: str,
        token_manager: BDITokenManager,
        store: GrantStore,
        require_auth: bool = False,
    ) -> None:
        self.app = app
        self.peer_id = peer_id
        self.token_manager = token_manager
        self.store = store
        self.require_auth = require_auth

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope.get("method", "").upper() != "POST":
            await self.app(scope, receive, send)
            return

        headers = {
            k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])
        }
        auth_header = headers.get("authorization", "")
        has_bdi_header = "x-bdi-grant-id" in headers

        token: str | None = None
        if auth_header.lower().startswith("bearer "):
            token = auth_header[7:].strip() or None

        if not token and not self.require_auth and not has_bdi_header:
            await self.app(scope, receive, send)
            return

        # Buffer request body once so we can inspect JSON-RPC method/id and replay to inner app
        chunks: list[bytes] = []
        more_body = True
        while more_body:
            msg = await receive()
            chunks.append(msg.get("body", b""))
            more_body = bool(msg.get("more_body", False))
        raw_body = b"".join(chunks)

        req_id: Any = None
        rpc_method: str | None = None
        rpc_params: dict[str, Any] = {}
        if raw_body:
            try:
                parsed = json.loads(raw_body)
                if isinstance(parsed, dict):
                    req_id = parsed.get("id")
                    rpc_method = parsed.get("method")
                    if isinstance(parsed.get("params"), dict):
                        rpc_params = parsed["params"]
            except json.JSONDecodeError:
                pass

        if not token:
            resp = _jsonrpc_error_response(
                req_id,
                InvalidTokenError.code,
                InvalidTokenError.error_type,
                "Missing Authorization Bearer token.",
            )
            await resp(scope, receive, send)
            return

        if (
            not self.require_auth
            and not has_bdi_header
            and self.token_manager._external_verifier is None
            and token.count(".") != 2
        ):
            await self._replay_to_app(scope, raw_body, receive, send)
            return

        try:
            claims = await self.token_manager.verify_token(
                token,
                expected_audience=self.peer_id,
            )
        except BDIError as exc:
            resp = _jsonrpc_error_response(req_id, exc.code, exc.error_type, exc.message)
            await resp(scope, receive, send)
            return

        header_grant_id = headers.get("x-bdi-grant-id")
        if header_grant_id and claims.grant_id and header_grant_id != claims.grant_id:
            resp = _jsonrpc_error_response(
                req_id,
                InvalidTokenError.code,
                InvalidTokenError.error_type,
                "X-BDI-Grant-ID header does not match token jti claim.",
            )
            await resp(scope, receive, send)
            return

        if claims.grant_id and await self.store.is_revoked(claims.grant_id):
            resp = _jsonrpc_error_response(
                req_id,
                GrantRevokedError.code,
                GrantRevokedError.error_type,
                f"Grant '{claims.grant_id}' has been revoked.",
            )
            await resp(scope, receive, send)
            return

        if rpc_method == "tools/call" and claims.is_bdi_grant:
            tool_name = str(rpc_params.get("name") or "")
            if "*" not in claims.scopes and tool_name not in claims.scopes:
                resp = _jsonrpc_error_response(
                    req_id,
                    ScopeViolationError.code,
                    ScopeViolationError.error_type,
                    f"Tool '{tool_name}' is not permitted by grant '{claims.grant_id}'.",
                )
                await resp(scope, receive, send)
                return

            if claims.grant_id:
                rem_ttl = max(1, int((claims.expires_at - claims.issued_at).total_seconds()))
                ok = await self.store.consume_if_single_use(
                    claims.grant_id,
                    force_single_use=claims.single_use,
                    ttl_seconds=rem_ttl,
                )
                if not ok:
                    resp = _jsonrpc_error_response(
                        req_id,
                        GrantRevokedError.code,
                        GrantRevokedError.error_type,
                        f"Single-use grant '{claims.grant_id}' was already consumed.",
                    )
                    await resp(scope, receive, send)
                    return

        await self._replay_to_app(scope, raw_body, receive, send)

    async def _replay_to_app(
        self,
        scope: Scope,
        raw_body: bytes,
        receive: Receive,
        send: Send,
    ) -> None:
        replayed = False

        async def _replay_receive() -> dict[str, Any]:
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": raw_body, "more_body": False}
            return await receive()

        await self.app(scope, _replay_receive, send)
