"""Abstract async GrantStore interface for managing BDI grants, revocations, and routes."""

from __future__ import annotations

from abc import ABC, abstractmethod

from fastmcp_bdi.protocol.grants import (
    EventSubscriptionRecord,
    InitiativeGrant,
    MediatedRouteRecord,
    RegisteredPeer,
)


class GrantStore(ABC):
    """Pluggable storage backend for BDI grants, revocations, and router state."""

    # --- Inbound grants (grants received from remote peers so this node can call back) ---

    @abstractmethod
    async def save_inbound_grant(self, grant: InitiativeGrant) -> None:
        """Persist an inbound grant until its expires_at TTL."""

    @abstractmethod
    async def get_inbound_grant(self, grant_id: str) -> InitiativeGrant | None:
        """Retrieve an inbound grant if present and not expired."""

    @abstractmethod
    async def delete_inbound_grant(self, grant_id: str) -> bool:
        """Remove an inbound grant, returning True if it existed."""

    @abstractmethod
    async def list_inbound_grants(self) -> list[InitiativeGrant]:
        """List all active (non-expired) inbound grants."""

    # --- Issued grants & revocations (grants minted by this node) ---

    @abstractmethod
    async def save_issued_grant(self, grant: InitiativeGrant) -> None:
        """Record an issued grant so incoming reverse calls can verify revocation/single_use."""

    @abstractmethod
    async def get_issued_grant(self, grant_id: str) -> InitiativeGrant | None:
        """Fetch an active issued grant if not expired."""

    @abstractmethod
    async def revoke_grant(self, grant_id: str, ttl_seconds: int = 86400) -> bool:
        """Mark a grant_id as revoked/consumed for the remainder of its lifetime."""

    @abstractmethod
    async def is_revoked(self, grant_id: str) -> bool:
        """Return True if grant_id has been explicitly revoked or consumed."""

    @abstractmethod
    async def consume_if_single_use(
        self,
        grant_id: str,
        *,
        force_single_use: bool = False,
        ttl_seconds: int = 3600,
    ) -> bool:
        """Atomically consume a single_use issued grant.

        Returns True if the call is allowed to proceed, or False if the grant was
        already consumed/revoked.
        """

    # --- Router state (peers & mediated routes) ---

    @abstractmethod
    async def save_peer(self, peer: RegisteredPeer) -> None:
        """Register or update a peer in the router directory."""

    @abstractmethod
    async def get_peer(self, peer_id: str) -> RegisteredPeer | None:
        """Retrieve a registered peer by peer_id."""

    @abstractmethod
    async def list_peers(self) -> list[RegisteredPeer]:
        """List all registered peers."""

    @abstractmethod
    async def delete_peer(self, peer_id: str) -> bool:
        """Unregister a peer."""

    @abstractmethod
    async def save_route(self, route: MediatedRouteRecord) -> None:
        """Save an ephemeral mediated route keyed by proxy_grant_id with TTL."""

    @abstractmethod
    async def get_route_by_proxy_grant(self, proxy_grant_id: str) -> MediatedRouteRecord | None:
        """Fetch a mediated route by its proxy_grant_id if still within TTL."""

    @abstractmethod
    async def delete_route(self, proxy_grant_id: str) -> bool:
        """Delete a mediated route."""

    # --- Event subscriptions (reverse-initiative event bus) ---

    @abstractmethod
    async def save_subscription(self, subscription: EventSubscriptionRecord) -> None:
        """Persist or update a declarative event subscription until its expires_at TTL."""

    @abstractmethod
    async def get_subscription(self, subscription_id: str) -> EventSubscriptionRecord | None:
        """Retrieve an active event subscription by subscription_id."""

    @abstractmethod
    async def delete_subscription(self, subscription_id: str) -> bool:
        """Delete an event subscription, returning True if it existed."""

    @abstractmethod
    async def list_subscriptions(
        self,
        *,
        subscriber_peer_id: str | None = None,
        tenant_id: str | None = None,
    ) -> list[EventSubscriptionRecord]:
        """List all active (non-expired) event subscriptions, optionally filtered."""
