"""Durable SQLite WAL GrantStore using Python stdlib sqlite3 (zero extra dependencies)."""

from __future__ import annotations

import asyncio
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastmcp_bdi.protocol.grants import (
    EventSubscriptionRecord,
    InitiativeGrant,
    MediatedRouteRecord,
    RegisteredPeer,
)
from fastmcp_bdi.store.base import GrantStore


class SQLiteGrantStore(GrantStore):
    """Durable single-host GrantStore persisted in SQLite WAL mode with automatic TTL cleanup."""

    def __init__(self, db_path: str | Path) -> None:
        self._path = Path(db_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = asyncio.Lock()
        self._conn = sqlite3.connect(str(self._path), check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=NORMAL")
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS bdi_kv (
                namespace TEXT NOT NULL,
                item_id TEXT NOT NULL,
                payload TEXT NOT NULL,
                expires_ts REAL,
                PRIMARY KEY (namespace, item_id)
            );
            CREATE INDEX IF NOT EXISTS idx_bdi_kv_exp ON bdi_kv(expires_ts);
            """
        )
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def _now_ts(self) -> float:
        return datetime.now(UTC).timestamp()

    def _purge_expired_sync(self, now_ts: float) -> None:
        self._conn.execute(
            "DELETE FROM bdi_kv WHERE expires_ts IS NOT NULL AND expires_ts <= ?",
            (now_ts,),
        )

    def _put_sync(
        self, namespace: str, item_id: str, payload: str, expires_ts: float | None
    ) -> None:
        now_ts = self._now_ts()
        self._purge_expired_sync(now_ts)
        if expires_ts is not None and expires_ts <= now_ts:
            self._conn.commit()
            return
        self._conn.execute(
            """
            INSERT INTO bdi_kv(namespace, item_id, payload, expires_ts)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(namespace, item_id) DO UPDATE SET
                payload=excluded.payload,
                expires_ts=excluded.expires_ts
            """,
            (namespace, item_id, payload, expires_ts),
        )
        self._conn.commit()

    def _get_sync(self, namespace: str, item_id: str) -> str | None:
        now_ts = self._now_ts()
        self._purge_expired_sync(now_ts)
        row = self._conn.execute(
            "SELECT payload FROM bdi_kv WHERE namespace = ? AND item_id = ?",
            (namespace, item_id),
        ).fetchone()
        self._conn.commit()
        return str(row[0]) if row else None

    def _del_sync(self, namespace: str, item_id: str) -> bool:
        now_ts = self._now_ts()
        self._purge_expired_sync(now_ts)
        cur = self._conn.execute(
            "DELETE FROM bdi_kv WHERE namespace = ? AND item_id = ?",
            (namespace, item_id),
        )
        self._conn.commit()
        return cur.rowcount > 0

    def _list_sync(self, namespace: str) -> list[str]:
        now_ts = self._now_ts()
        self._purge_expired_sync(now_ts)
        rows = self._conn.execute(
            "SELECT payload FROM bdi_kv WHERE namespace = ? ORDER BY item_id",
            (namespace,),
        ).fetchall()
        self._conn.commit()
        return [str(r[0]) for r in rows]

    async def save_inbound_grant(self, grant: InitiativeGrant) -> None:
        async with self._lock:
            if not grant.is_expired():
                self._put_sync(
                    "inbound",
                    grant.grant_id,
                    grant.model_dump_json(),
                    grant.expires_at.timestamp(),
                )

    async def get_inbound_grant(self, grant_id: str) -> InitiativeGrant | None:
        async with self._lock:
            raw = self._get_sync("inbound", grant_id)
            return InitiativeGrant.model_validate_json(raw) if raw else None

    async def delete_inbound_grant(self, grant_id: str) -> bool:
        async with self._lock:
            return self._del_sync("inbound", grant_id)

    async def list_inbound_grants(self) -> list[InitiativeGrant]:
        async with self._lock:
            return [InitiativeGrant.model_validate_json(r) for r in self._list_sync("inbound")]

    async def save_issued_grant(self, grant: InitiativeGrant) -> None:
        async with self._lock:
            if not grant.is_expired():
                self._put_sync(
                    "issued",
                    grant.grant_id,
                    grant.model_dump_json(),
                    grant.expires_at.timestamp(),
                )

    async def get_issued_grant(self, grant_id: str) -> InitiativeGrant | None:
        async with self._lock:
            raw = self._get_sync("issued", grant_id)
            return InitiativeGrant.model_validate_json(raw) if raw else None

    async def revoke_grant(self, grant_id: str, ttl_seconds: int = 86400) -> bool:
        async with self._lock:
            raw_issued = self._get_sync("issued", grant_id)
            issued = InitiativeGrant.model_validate_json(raw_issued) if raw_issued else None
            d1 = self._del_sync("inbound", grant_id)
            d2 = self._del_sync("issued", grant_id)
            has_route = self._get_sync("route", grant_id) is not None
            effective_ttl = (
                max(1, issued.ttl_remaining_seconds()) if issued else max(1, ttl_seconds)
            )
            exp_ts = (datetime.now(UTC) + timedelta(seconds=effective_ttl)).timestamp()
            self._put_sync("revoked", grant_id, "1", exp_ts)
            return bool(d1 or d2 or has_route)

    async def is_revoked(self, grant_id: str) -> bool:
        async with self._lock:
            return self._get_sync("revoked", grant_id) is not None

    async def consume_if_single_use(
        self,
        grant_id: str,
        *,
        force_single_use: bool = False,
        ttl_seconds: int = 3600,
    ) -> bool:
        async with self._lock:
            if (
                self._get_sync("revoked", grant_id) is not None
                or self._get_sync("consumed", grant_id) is not None
            ):
                return False
            raw_issued = self._get_sync("issued", grant_id)
            issued = InitiativeGrant.model_validate_json(raw_issued) if raw_issued else None
            is_su = force_single_use or (issued is not None and issued.single_use)
            if is_su:
                ttl = (
                    max(1, issued.ttl_remaining_seconds())
                    if issued is not None
                    else max(1, ttl_seconds)
                )
                exp_ts = (datetime.now(UTC) + timedelta(seconds=ttl)).timestamp()
                self._del_sync("issued", grant_id)
                self._put_sync("consumed", grant_id, "1", exp_ts)
            return True

    async def save_peer(self, peer: RegisteredPeer) -> None:
        async with self._lock:
            self._put_sync("peer", peer.peer_id, peer.model_dump_json(), None)

    async def get_peer(self, peer_id: str) -> RegisteredPeer | None:
        async with self._lock:
            raw = self._get_sync("peer", peer_id)
            return RegisteredPeer.model_validate_json(raw) if raw else None

    async def list_peers(self) -> list[RegisteredPeer]:
        async with self._lock:
            return [RegisteredPeer.model_validate_json(r) for r in self._list_sync("peer")]

    async def delete_peer(self, peer_id: str) -> bool:
        async with self._lock:
            return self._del_sync("peer", peer_id)

    async def save_route(self, route: MediatedRouteRecord) -> None:
        async with self._lock:
            self._put_sync(
                "route",
                route.proxy_grant_id,
                route.model_dump_json(),
                route.expires_at.timestamp(),
            )

    async def get_route_by_proxy_grant(self, proxy_grant_id: str) -> MediatedRouteRecord | None:
        async with self._lock:
            raw = self._get_sync("route", proxy_grant_id)
            return MediatedRouteRecord.model_validate_json(raw) if raw else None

    async def delete_route(self, proxy_grant_id: str) -> bool:
        async with self._lock:
            return self._del_sync("route", proxy_grant_id)

    async def save_subscription(self, subscription: EventSubscriptionRecord) -> None:
        async with self._lock:
            if not subscription.is_expired():
                exp_ts = min(
                    subscription.expires_at.timestamp(),
                    subscription.subscriber_grant.expires_at.timestamp(),
                )
                self._put_sync(
                    "sub",
                    subscription.subscription_id,
                    subscription.model_dump_json(),
                    exp_ts,
                )

    async def get_subscription(self, subscription_id: str) -> EventSubscriptionRecord | None:
        async with self._lock:
            raw = self._get_sync("sub", subscription_id)
            if not raw:
                return None
            sub = EventSubscriptionRecord.model_validate_json(raw)
            if sub.is_expired():
                self._del_sync("sub", subscription_id)
                return None
            return sub

    async def delete_subscription(self, subscription_id: str) -> bool:
        async with self._lock:
            return self._del_sync("sub", subscription_id)

    async def list_subscriptions(
        self,
        *,
        subscriber_peer_id: str | None = None,
        tenant_id: str | None = None,
    ) -> list[EventSubscriptionRecord]:
        async with self._lock:
            subs: list[EventSubscriptionRecord] = []
            for raw in self._list_sync("sub"):
                sub = EventSubscriptionRecord.model_validate_json(raw)
                if sub.is_expired():
                    self._del_sync("sub", sub.subscription_id)
                    continue
                if subscriber_peer_id is not None and sub.subscriber_peer_id != subscriber_peer_id:
                    continue
                if tenant_id is not None and sub.tenant_id not in (None, tenant_id):
                    continue
                subs.append(sub)
            return subs
