"""Pluggable domain-agnostic authorization policies for BDIRouter."""

from __future__ import annotations

from abc import ABC, abstractmethod


class RoutePolicy(ABC):
    """Abstract authorization policy deciding whether caller_peer may invoke target_peer.tool."""

    @abstractmethod
    async def is_allowed(
        self,
        caller_peer_id: str,
        target_peer_id: str,
        target_tool: str,
    ) -> bool:
        """Return True if the route is permitted."""


class AllowAllRoutePolicy(RoutePolicy):
    """Zero-config policy allowing all registered peers to route through the broker."""

    async def is_allowed(
        self,
        caller_peer_id: str,
        target_peer_id: str,
        target_tool: str,
    ) -> bool:
        return True


class ACLRoutePolicy(RoutePolicy):
    """Declarative matrix policy mapping caller_peer_id -> target_peer_id -> allowed_tools.

    Supports `"*"` wildcards at caller, target, or tool level.
    Example:
        ACLRoutePolicy({
            "voice-agent": {"autocad-agent": {"generate_floorplan"}, "web-agent": {"*"}},
            "omnichannel": {"billing-worker": {"generate_batch_invoice"}},
        })
    """

    def __init__(self, rules: dict[str, dict[str, set[str] | list[str]]]) -> None:
        self._rules: dict[str, dict[str, set[str]]] = {
            caller: {target: set(tools) for target, tools in targets.items()}
            for caller, targets in rules.items()
        }

    def allow(self, caller_peer_id: str, target_peer_id: str, tools: set[str] | list[str]) -> None:
        self._rules.setdefault(caller_peer_id, {}).setdefault(target_peer_id, set()).update(tools)

    async def is_allowed(
        self,
        caller_peer_id: str,
        target_peer_id: str,
        target_tool: str,
    ) -> bool:
        for caller_key in (caller_peer_id, "*"):
            target_map = self._rules.get(caller_key)
            if not target_map:
                continue
            for target_key in (target_peer_id, "*"):
                allowed_tools = target_map.get(target_key)
                if not allowed_tools:
                    continue
                if "*" in allowed_tools or target_tool in allowed_tools:
                    return True
        return False
