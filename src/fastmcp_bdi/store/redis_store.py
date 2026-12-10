"""Distributed Redis GrantStore leveraging native Redis EXPIRE TTLs."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastmcp_bdi.protocol.grants import (
    EventSubscriptionRecord,
    InitiativeGrant,
    MediatedRouteRecord,
    RegisteredPeer,
)
from fastmcp_bdi.store.base import GrantStore


class RedisGrantStore(GrantStore):
    """Distributed async Redis store for multi-worker FastMCPBDI nodes and BDIRouter clusters."""

    def __init__(self, redis_client: Any, *, key_prefix: str = "fastmcp_bdi") -> None:
        self._redis = redis_client
        self._prefix = key_prefix.rstrip(":")

    @classmethod
    def from_url(
        cls,
        url: str = "redis://localhost:6379/0",
        *,
        key_prefix: str = "fastmcp_bdi",
        **kwargs: Any,
    ) -> RedisGrantStore:
        import redis.asyncio as aioredis

        client = aioredis.from_url(url, decode_responses=True, **kwargs)
        return cls(client, key_prefix=key_prefix)

    def _k(self, namespace: str, item_id: str) -> str:
        return f"{self._prefix}:{namespace}:{item_id}"

    @staticmethod
    def _decode(raw: str | bytes | None) -> str | None:
        if raw is None:
            return None
        if isinstance(raw, bytes):
            return raw.decode("utf-8")
        return raw

    async def save_inbound_grant(self, grant: InitiativeGrant) -> None:
        ttl = grant.ttl_remaining_seconds()
        if ttl <= 0:
            return
        await self._redis.set(
            self._k("inbound", grant.grant_id),
            grant.model_dump_json(),
            ex=ttl,
        )

    async def get_inbound_grant(self, grant_id: str) -> InitiativeGrant | None:
        raw = self._decode(await self._redis.get(self._k("inbound", grant_id)))
        if not raw:
            return None
        grant = InitiativeGrant.model_validate_json(raw)
        if grant.is_expired():
            await self._redis.delete(self._k("inbound", grant_id))
            return None
        return grant

    async def delete_inbound_grant(self, grant_id: str) -> bool:
        deleted = await self._redis.delete(self._k("inbound", grant_id))
        return bool(deleted)

    async def list_inbound_grants(self) -> list[InitiativeGrant]:
        pattern = self._k("inbound", "*")
        grants: list[InitiativeGrant] = []
        async for key in self._redis.scan_iter(match=pattern):
            raw = self._decode(await self._redis.get(key))
            if raw:
                grant = InitiativeGrant.model_validate_json(raw)
                if not grant.is_expired():
                    grants.append(grant)
        return grants

    async def save_issued_grant(self, grant: InitiativeGrant) -> None:
        ttl = grant.ttl_remaining_seconds()
        if ttl <= 0:
            return
        await self._redis.set(
            self._k("issued", grant.grant_id),
            grant.model_dump_json(),
            ex=ttl,
        )

    async def get_issued_grant(self, grant_id: str) -> InitiativeGrant | None:
        raw = self._decode(await self._redis.get(self._k("issued", grant_id)))
        if not raw:
            return None
        grant = InitiativeGrant.model_validate_json(raw)
        if grant.is_expired():
            await self._redis.delete(self._k("issued", grant_id))
            return None
        return grant

    async def revoke_grant(self, grant_id: str, ttl_seconds: int = 86400) -> bool:
        issued = await self.get_issued_grant(grant_id)
        inbound_deleted = await self._redis.delete(self._k("inbound", grant_id))
        issued_deleted = await self._redis.delete(self._k("issued", grant_id))
        route_exists = await self._redis.exists(self._k("route", grant_id))
        effective_ttl = max(1, issued.ttl_remaining_seconds()) if issued else max(1, ttl_seconds)
        await self._redis.set(self._k("revoked", grant_id), "1", ex=effective_ttl)
        return bool(inbound_deleted or issued_deleted or route_exists)

    async def is_revoked(self, grant_id: str) -> bool:
        return bool(await self._redis.exists(self._k("revoked", grant_id)))

    async def consume_if_single_use(
        self,
        grant_id: str,
        *,
        force_single_use: bool = False,
        ttl_seconds: int = 3600,
    ) -> bool:
        if await self.is_revoked(grant_id) or await self._redis.exists(
            self._k("consumed", grant_id)
        ):
            return False
        issued = await self.get_issued_grant(grant_id)
        is_su = force_single_use or (issued is not None and issued.single_use)
        if is_su:
            ttl = (
                max(1, issued.ttl_remaining_seconds())
                if issued is not None
                else max(1, ttl_seconds)
            )
            # Atomic SET NX ensures only one concurrent caller can consume a single_use grant
            acquired = await self._redis.set(
                self._k("consumed", grant_id),
                "1",
                ex=ttl,
                nx=True,
            )
            if not acquired:
                return False
            await self._redis.delete(self._k("issued", grant_id))
        return True

    async def save_peer(self, peer: RegisteredPeer) -> None:
        await self._redis.hset(
            f"{self._prefix}:peers",
            peer.peer_id,
            peer.model_dump_json(),
        )

    async def get_peer(self, peer_id: str) -> RegisteredPeer | None:
        raw = self._decode(await self._redis.hget(f"{self._prefix}:peers", peer_id))
        if not raw:
            return None
        return RegisteredPeer.model_validate_json(raw)

    async def list_peers(self) -> list[RegisteredPeer]:
        raw_map = await self._redis.hgetall(f"{self._prefix}:peers")
        peers: list[RegisteredPeer] = []
        for raw_val in raw_map.values():
            decoded = self._decode(raw_val)
            if decoded:
                peers.append(RegisteredPeer.model_validate_json(decoded))
        return peers

    async def delete_peer(self, peer_id: str) -> bool:
        removed = await self._redis.hdel(f"{self._prefix}:peers", peer_id)
        return bool(removed)

    async def save_route(self, route: MediatedRouteRecord) -> None:
        ttl = int((route.expires_at - datetime.now(UTC)).total_seconds())
        if ttl <= 0:
            return
        await self._redis.set(
            self._k("route", route.proxy_grant_id),
            route.model_dump_json(),
            ex=ttl,
        )

    async def get_route_by_proxy_grant(self, proxy_grant_id: str) -> MediatedRouteRecord | None:
        raw = self._decode(await self._redis.get(self._k("route", proxy_grant_id)))
        if not raw:
            return None
        route = MediatedRouteRecord.model_validate_json(raw)
        if datetime.now(UTC) >= route.expires_at:
            await self._redis.delete(self._k("route", proxy_grant_id))
            return None
        return route

    async def delete_route(self, proxy_grant_id: str) -> bool:
        deleted = await self._redis.delete(self._k("route", proxy_grant_id))
        return bool(deleted)

    async def save_subscription(self, subscription: EventSubscriptionRecord) -> None:
        now = datetime.now(UTC)
        ttl = min(
            int((subscription.expires_at - now).total_seconds()),
            subscription.subscriber_grant.ttl_remaining_seconds(now),
        )
        if ttl <= 0:
            return
        await self._redis.set(
            self._k("sub", subscription.subscription_id),
            subscription.model_dump_json(),
            ex=ttl,
        )

    async def get_subscription(self, subscription_id: str) -> EventSubscriptionRecord | None:
        raw = self._decode(await self._redis.get(self._k("sub", subscription_id)))
        if not raw:
            return None
        sub = EventSubscriptionRecord.model_validate_json(raw)
        if sub.is_expired():
            await self._redis.delete(self._k("sub", subscription_id))
            return None
        return sub

    async def delete_subscription(self, subscription_id: str) -> bool:
        deleted = await self._redis.delete(self._k("sub", subscription_id))
        return bool(deleted)

    async def list_subscriptions(
        self,
        *,
        subscriber_peer_id: str | None = None,
        tenant_id: str | None = None,
    ) -> list[EventSubscriptionRecord]:
        pattern = self._k("sub", "*")
        subs: list[EventSubscriptionRecord] = []
        async for key in self._redis.scan_iter(match=pattern):
            raw = self._decode(await self._redis.get(key))
            if not raw:
                continue
            sub = EventSubscriptionRecord.model_validate_json(raw)
            if sub.is_expired():
                await self._redis.delete(key)
                continue
            if subscriber_peer_id is not None and sub.subscriber_peer_id != subscriber_peer_id:
                continue
            if tenant_id is not None and sub.tenant_id not in (None, tenant_id):
                continue
            subs.append(sub)
        return subs
