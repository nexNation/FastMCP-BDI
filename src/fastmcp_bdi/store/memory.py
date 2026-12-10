"""Zero-config async in-memory GrantStore with automatic TTL cleanup."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

from fastmcp_bdi.protocol.grants import (
    EventSubscriptionRecord,
    InitiativeGrant,
    MediatedRouteRecord,
    RegisteredPeer,
)
from fastmcp_bdi.store.base import GrantStore


class MemoryGrantStore(GrantStore):
    """Async task-safe in-memory store for local development, testing, and single-process nodes."""

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._inbound: dict[str, InitiativeGrant] = {}
        self._issued: dict[str, InitiativeGrant] = {}
        self._revoked: dict[str, datetime] = {}
        self._consumed: dict[str, datetime] = {}
        self._peers: dict[str, RegisteredPeer] = {}
        self._routes: dict[str, MediatedRouteRecord] = {}
        self._subscriptions: dict[str, EventSubscriptionRecord] = {}

    def _purge_expired_unlocked(self) -> None:
        now = datetime.now(UTC)
        for gid in [k for k, v in self._inbound.items() if v.is_expired(now)]:
            self._inbound.pop(gid, None)
        for gid in [k for k, v in self._issued.items() if v.is_expired(now)]:
            self._issued.pop(gid, None)
        for gid in [k for k, exp in self._revoked.items() if now >= exp]:
            self._revoked.pop(gid, None)
        for gid in [k for k, exp in self._consumed.items() if now >= exp]:
            self._consumed.pop(gid, None)
        for pid in [k for k, r in self._routes.items() if now >= r.expires_at]:
            self._routes.pop(pid, None)
        for sid in [k for k, s in self._subscriptions.items() if s.is_expired(now)]:
            self._subscriptions.pop(sid, None)

    async def save_inbound_grant(self, grant: InitiativeGrant) -> None:
        async with self._lock:
            self._purge_expired_unlocked()
            if not grant.is_expired():
                self._inbound[grant.grant_id] = grant

    async def get_inbound_grant(self, grant_id: str) -> InitiativeGrant | None:
        async with self._lock:
            self._purge_expired_unlocked()
            return self._inbound.get(grant_id)

    async def delete_inbound_grant(self, grant_id: str) -> bool:
        async with self._lock:
            self._purge_expired_unlocked()
            return self._inbound.pop(grant_id, None) is not None

    async def list_inbound_grants(self) -> list[InitiativeGrant]:
        async with self._lock:
            self._purge_expired_unlocked()
            return list(self._inbound.values())

    async def save_issued_grant(self, grant: InitiativeGrant) -> None:
        async with self._lock:
            self._purge_expired_unlocked()
            if not grant.is_expired():
                self._issued[grant.grant_id] = grant

    async def get_issued_grant(self, grant_id: str) -> InitiativeGrant | None:
        async with self._lock:
            self._purge_expired_unlocked()
            return self._issued.get(grant_id)

    async def revoke_grant(self, grant_id: str, ttl_seconds: int = 86400) -> bool:
        async with self._lock:
            self._purge_expired_unlocked()
            existed = (
                grant_id in self._issued or grant_id in self._inbound or grant_id in self._routes
            )
            issued = self._issued.pop(grant_id, None)
            self._inbound.pop(grant_id, None)
            effective_ttl = (
                max(1, issued.ttl_remaining_seconds()) if issued else max(1, ttl_seconds)
            )
            self._revoked[grant_id] = datetime.now(UTC) + timedelta(seconds=effective_ttl)
            return existed

    async def is_revoked(self, grant_id: str) -> bool:
        async with self._lock:
            self._purge_expired_unlocked()
            return grant_id in self._revoked

    async def consume_if_single_use(
        self,
        grant_id: str,
        *,
        force_single_use: bool = False,
        ttl_seconds: int = 3600,
    ) -> bool:
        async with self._lock:
            self._purge_expired_unlocked()
            if grant_id in self._revoked or grant_id in self._consumed:
                return False
            issued = self._issued.get(grant_id)
            is_su = force_single_use or (issued is not None and issued.single_use)
            if is_su:
                ttl = (
                    max(1, issued.ttl_remaining_seconds())
                    if issued is not None
                    else max(1, ttl_seconds)
                )
                self._issued.pop(grant_id, None)
                self._consumed[grant_id] = datetime.now(UTC) + timedelta(seconds=ttl)
            return True

    async def save_peer(self, peer: RegisteredPeer) -> None:
        async with self._lock:
            self._peers[peer.peer_id] = peer

    async def get_peer(self, peer_id: str) -> RegisteredPeer | None:
        async with self._lock:
            return self._peers.get(peer_id)

    async def list_peers(self) -> list[RegisteredPeer]:
        async with self._lock:
            return list(self._peers.values())

    async def delete_peer(self, peer_id: str) -> bool:
        async with self._lock:
            return self._peers.pop(peer_id, None) is not None

    async def save_route(self, route: MediatedRouteRecord) -> None:
        async with self._lock:
            self._purge_expired_unlocked()
            if datetime.now(UTC) < route.expires_at:
                self._routes[route.proxy_grant_id] = route

    async def get_route_by_proxy_grant(self, proxy_grant_id: str) -> MediatedRouteRecord | None:
        async with self._lock:
            self._purge_expired_unlocked()
            return self._routes.get(proxy_grant_id)

    async def delete_route(self, proxy_grant_id: str) -> bool:
        async with self._lock:
            self._purge_expired_unlocked()
            return self._routes.pop(proxy_grant_id, None) is not None

    async def save_subscription(self, subscription: EventSubscriptionRecord) -> None:
        async with self._lock:
            self._purge_expired_unlocked()
            if not subscription.is_expired():
                self._subscriptions[subscription.subscription_id] = subscription

    async def get_subscription(self, subscription_id: str) -> EventSubscriptionRecord | None:
        async with self._lock:
            self._purge_expired_unlocked()
            return self._subscriptions.get(subscription_id)

    async def delete_subscription(self, subscription_id: str) -> bool:
        async with self._lock:
            self._purge_expired_unlocked()
            return self._subscriptions.pop(subscription_id, None) is not None

    async def list_subscriptions(
        self,
        *,
        subscriber_peer_id: str | None = None,
        tenant_id: str | None = None,
    ) -> list[EventSubscriptionRecord]:
        async with self._lock:
            self._purge_expired_unlocked()
            items = list(self._subscriptions.values())
            if subscriber_peer_id is not None:
                items = [s for s in items if s.subscriber_peer_id == subscriber_peer_id]
            if tenant_id is not None:
                items = [s for s in items if s.tenant_id in (None, tenant_id)]
            return items
