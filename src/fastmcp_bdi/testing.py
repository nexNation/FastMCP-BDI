"""Zero-port multi-node ASGI test mesh for testing FastMCPBDI peers and BDIRouter over HTTP."""

from __future__ import annotations

from contextlib import AsyncExitStack
from typing import Any
from urllib.parse import urlparse

import httpx2

from fastmcp_bdi.peer import FastMCPBDI


class _HostRoutingASGIApp:
    """Routes ASGI HTTP requests by URL hostname to registered FastMCPBDI Starlette apps."""

    def __init__(self, apps_by_host: dict[str, Any]) -> None:
        self._apps = apps_by_host

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        host = ""
        for k, v in scope.get("headers", []):
            if k.lower() == b"host":
                host = v.decode("latin-1").split(":")[0].lower()
                break
        if not host and scope.get("server"):
            host = str(scope["server"][0]).lower()

        target_app = self._apps.get(host)
        if target_app is None:
            raise LookupError(
                f"No FastMCPBDI peer registered in VirtualBDIMesh for host '{host}'. "
                f"Known hosts: {sorted(self._apps.keys())}"
            )
        await target_app(scope, receive, send)


class VirtualBDIMesh:
    """In-memory multi-host Streamable HTTP mesh running real Starlette/FastMCP ASGI lifespans.

    Allows multiple `FastMCPBDI` peers and `BDIRouter` brokers to communicate over full
    Streamable HTTP + OAuth Bearer headers without opening OS TCP ports.
    """

    def __init__(self, *peers: FastMCPBDI) -> None:
        self._peers: list[FastMCPBDI] = list(peers)
        self._apps_by_host: dict[str, Any] = {}
        self._router_app = _HostRoutingASGIApp(self._apps_by_host)
        self._stack: AsyncExitStack | None = None

    def add_peer(self, peer: FastMCPBDI) -> None:
        self._peers.append(peer)

    def client_factory(
        self,
        headers: dict[str, str] | None = None,
        timeout: Any = None,
        auth: Any = None,
        follow_redirects: bool = True,
        **_kwargs: Any,
    ) -> httpx2.AsyncClient:
        return httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app=self._router_app),
            headers=headers,
            timeout=timeout,
            auth=auth,
            follow_redirects=follow_redirects,
        )

    async def __aenter__(self) -> VirtualBDIMesh:
        self._stack = AsyncExitStack()
        await self._stack.__aenter__()

        for peer in self._peers:
            parsed = urlparse(peer.public_uri)
            host = (parsed.hostname or "").lower()
            mcp_path = parsed.path or "/mcp"
            peer._httpx_client_factory = self.client_factory
            app = peer.http_app(path=mcp_path)
            await self._stack.enter_async_context(app.lifespan(app))
            self._apps_by_host[host] = app

        return self

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        if self._stack is not None:
            await self._stack.__aexit__(exc_type, exc, tb)
            self._stack = None
