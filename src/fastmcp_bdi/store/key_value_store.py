"""Pluggable GrantStore backed by FastMCP 4.2's native AsyncKeyValue (`py-key-value-aio`).

Unlocks 20+ storage backends out of the box (pure-Python local `FileTreeStore`, `DiskStore`,
`FirestoreStore`, `DynamoDBStore`, `PostgreSQLStore`, `S3Store`, `ValkeyStore`, `VaultStore`,
`MemoryStore`, etc.) with native TTL management.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from pathlib import Path

from key_value.aio.protocols.key_value import AsyncKeyValue
from key_value.aio.stores.filetree import FileTreeStore

from fastmcp_bdi.protocol.grants import (
    EventSubscriptionRecord,
    InitiativeGrant,
    MediatedRouteRecord,
    RegisteredPeer,
)
from fastmcp_bdi.store.base import GrantStore


class KeyValueGrantStore(GrantStore):
    """Adapter bridging any FastMCP `AsyncKeyValue` backend to `fastmcp-bdi`'s `GrantStore`."""

    def __init__(self, kv: AsyncKeyValue, *, namespace: str = "fastmcp_bdi") -> None:
        self._kv = kv
        self._ns = namespace
        self._lock = asyncio.Lock()

    @classmethod
    def from_filetree(
        cls,
        directory: str | Path = "./.bdi_state",
        *,
        namespace: str = "fastmcp_bdi",
    ) -> KeyValueGrantStore:
        """100% pure-Python zero-daemon persistent file store with automatic TTL expiration."""
        base = Path(directory)
        store = FileTreeStore(
            data_directory=base / "data",
            metadata_directory=base / "meta",
            auto_create=True,
        )
        return cls(store, namespace=namespace)

    def _col(self, name: str) -> str:
        return f"{self._ns}_{name}"

    async def _get_index_ids(self, index_name: str) -> list[str]:
        doc = await self._kv.get("_ids", collection=self._col(index_name))
        if not doc or not isinstance(doc.get("ids"), list):
            return []
        return [str(x) for x in doc["ids"]]

    async def _set_index_ids(self, index_name: str, ids: list[str]) -> None:
        await self._kv.put("_ids", {"ids": sorted(set(ids))}, collection=self._col(index_name))

    async def save_inbound_grant(self, grant: InitiativeGrant) -> None:
        ttl = grant.ttl_remaining_seconds()
        if ttl <= 0:
            return
        async with self._lock:
            await self._kv.put(
                grant.grant_id,
                grant.model_dump(mode="json"),
                collection=self._col("inbound"),
                ttl=float(ttl),
            )
            ids = await self._get_index_ids("inbound_idx")
            ids.append(grant.grant_id)
            await self._set_index_ids("inbound_idx", ids)

    async def get_inbound_grant(self, grant_id: str) -> InitiativeGrant | None:
        doc = await self._kv.get(grant_id, collection=self._col("inbound"))
        if not doc:
            return None
        grant = InitiativeGrant.model_validate(doc)
        if grant.is_expired():
            await self.delete_inbound_grant(grant_id)
            return None
        return grant

    async def delete_inbound_grant(self, grant_id: str) -> bool:
        async with self._lock:
            deleted = await self._kv.delete(grant_id, collection=self._col("inbound"))
            ids = await self._get_index_ids("inbound_idx")
            if grant_id in ids:
                await self._set_index_ids("inbound_idx", [i for i in ids if i != grant_id])
            return bool(deleted)

    async def list_inbound_grants(self) -> list[InitiativeGrant]:
        ids = await self._get_index_ids("inbound_idx")
        active: list[InitiativeGrant] = []
        active_ids: list[str] = []
        for gid in ids:
            doc = await self._kv.get(gid, collection=self._col("inbound"))
            if doc:
                grant = InitiativeGrant.model_validate(doc)
                if not grant.is_expired():
                    active.append(grant)
                    active_ids.append(gid)
        if len(active_ids) != len(ids):
            async with self._lock:
                await self._set_index_ids("inbound_idx", active_ids)
        return active

    async def save_issued_grant(self, grant: InitiativeGrant) -> None:
        ttl = grant.ttl_remaining_seconds()
        if ttl <= 0:
            return
        await self._kv.put(
            grant.grant_id,
            grant.model_dump(mode="json"),
            collection=self._col("issued"),
            ttl=float(ttl),
        )

    async def get_issued_grant(self, grant_id: str) -> InitiativeGrant | None:
        doc = await self._kv.get(grant_id, collection=self._col("issued"))
        if not doc:
            return None
        grant = InitiativeGrant.model_validate(doc)
        if grant.is_expired():
            await self._kv.delete(grant_id, collection=self._col("issued"))
            return None
        return grant

    async def revoke_grant(self, grant_id: str, ttl_seconds: int = 86400) -> bool:
        async with self._lock:
            issued = await self.get_issued_grant(grant_id)
            d_in = await self._kv.delete(grant_id, collection=self._col("inbound"))
            d_iss = await self._kv.delete(grant_id, collection=self._col("issued"))
            route_doc = await self._kv.get(grant_id, collection=self._col("route"))
            effective_ttl = (
                max(1, issued.ttl_remaining_seconds()) if issued else max(1, ttl_seconds)
            )
            await self._kv.put(
                grant_id,
                {"revoked": True},
                collection=self._col("revoked"),
                ttl=float(effective_ttl),
            )
            return bool(d_in or d_iss or route_doc)

    async def is_revoked(self, grant_id: str) -> bool:
        doc = await self._kv.get(grant_id, collection=self._col("revoked"))
        return doc is not None

    async def consume_if_single_use(
        self,
        grant_id: str,
        *,
        force_single_use: bool = False,
        ttl_seconds: int = 3600,
    ) -> bool:
        async with self._lock:
            if await self.is_revoked(grant_id):
                return False
            consumed = await self._kv.get(grant_id, collection=self._col("consumed"))
            if consumed is not None:
                return False
            issued = await self.get_issued_grant(grant_id)
            is_su = force_single_use or (issued is not None and issued.single_use)
            if is_su:
                ttl = (
                    max(1, issued.ttl_remaining_seconds())
                    if issued is not None
                    else max(1, ttl_seconds)
                )
                await self._kv.put(
                    grant_id,
                    {"consumed": True},
                    collection=self._col("consumed"),
                    ttl=float(ttl),
                )
                await self._kv.delete(grant_id, collection=self._col("issued"))
            return True

    async def save_peer(self, peer: RegisteredPeer) -> None:
        async with self._lock:
            await self._kv.put(
                peer.peer_id,
                peer.model_dump(mode="json"),
                collection=self._col("peers"),
            )
            ids = await self._get_index_ids("peers_idx")
            ids.append(peer.peer_id)
            await self._set_index_ids("peers_idx", ids)

    async def get_peer(self, peer_id: str) -> RegisteredPeer | None:
        doc = await self._kv.get(peer_id, collection=self._col("peers"))
        return RegisteredPeer.model_validate(doc) if doc else None

    async def list_peers(self) -> list[RegisteredPeer]:
        ids = await self._get_index_ids("peers_idx")
        peers: list[RegisteredPeer] = []
        for pid in ids:
            doc = await self._kv.get(pid, collection=self._col("peers"))
            if doc:
                peers.append(RegisteredPeer.model_validate(doc))
        return peers

    async def delete_peer(self, peer_id: str) -> bool:
        async with self._lock:
            deleted = await self._kv.delete(peer_id, collection=self._col("peers"))
            ids = await self._get_index_ids("peers_idx")
            if peer_id in ids:
                await self._set_index_ids("peers_idx", [i for i in ids if i != peer_id])
            return bool(deleted)

    async def save_route(self, route: MediatedRouteRecord) -> None:
        ttl = int((route.expires_at - datetime.now(UTC)).total_seconds())
        if ttl <= 0:
            return
        await self._kv.put(
            route.proxy_grant_id,
            route.model_dump(mode="json"),
            collection=self._col("route"),
            ttl=float(ttl),
        )

    async def get_route_by_proxy_grant(self, proxy_grant_id: str) -> MediatedRouteRecord | None:
        doc = await self._kv.get(proxy_grant_id, collection=self._col("route"))
        if not doc:
            return None
        route = MediatedRouteRecord.model_validate(doc)
        if datetime.now(UTC) >= route.expires_at:
            await self._kv.delete(proxy_grant_id, collection=self._col("route"))
            return None
        return route

    async def delete_route(self, proxy_grant_id: str) -> bool:
        return bool(await self._kv.delete(proxy_grant_id, collection=self._col("route")))

    async def save_subscription(self, subscription: EventSubscriptionRecord) -> None:
        if subscription.is_expired():
            return
        exp = min(subscription.expires_at, subscription.subscriber_grant.expires_at)
        ttl = int((exp - datetime.now(UTC)).total_seconds())
        if ttl <= 0:
            return
        async with self._lock:
            await self._kv.put(
                subscription.subscription_id,
                subscription.model_dump(mode="json"),
                collection=self._col("sub"),
                ttl=float(ttl),
            )
            ids = await self._get_index_ids("sub_idx")
            ids.append(subscription.subscription_id)
            await self._set_index_ids("sub_idx", ids)

    async def get_subscription(self, subscription_id: str) -> EventSubscriptionRecord | None:
        doc = await self._kv.get(subscription_id, collection=self._col("sub"))
        if not doc:
            return None
        sub = EventSubscriptionRecord.model_validate(doc)
        if sub.is_expired():
            await self.delete_subscription(subscription_id)
            return None
        return sub

    async def delete_subscription(self, subscription_id: str) -> bool:
        async with self._lock:
            deleted = await self._kv.delete(subscription_id, collection=self._col("sub"))
            ids = await self._get_index_ids("sub_idx")
            if subscription_id in ids:
                await self._set_index_ids("sub_idx", [i for i in ids if i != subscription_id])
            return bool(deleted)

    async def list_subscriptions(
        self,
        *,
        subscriber_peer_id: str | None = None,
        tenant_id: str | None = None,
    ) -> list[EventSubscriptionRecord]:
        ids = await self._get_index_ids("sub_idx")
        subs: list[EventSubscriptionRecord] = []
        active_ids: list[str] = []
        for sid in ids:
            doc = await self._kv.get(sid, collection=self._col("sub"))
            if not doc:
                continue
            sub = EventSubscriptionRecord.model_validate(doc)
            if sub.is_expired():
                await self._kv.delete(sid, collection=self._col("sub"))
                continue
            active_ids.append(sid)
            if subscriber_peer_id is not None and sub.subscriber_peer_id != subscriber_peer_id:
                continue
            if tenant_id is not None and sub.tenant_id not in (None, tenant_id):
                continue
            subs.append(sub)
        if len(active_ids) != len(ids):
            async with self._lock:
                await self._set_index_ids("sub_idx", active_ids)
        return subs
