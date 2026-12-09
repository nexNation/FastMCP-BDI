"""FastMCP-BDI: Bidirectional Initiative protocol extension for FastMCP 4.2+."""

from fastmcp_bdi.peer import FastMCPBDI
from fastmcp_bdi.protocol import (
    BDI_EXPERIMENTAL_KEY,
    BDI_PROTOCOL_ID,
    BDIError,
    BDIHandshakeCapability,
    ContractValidationError,
    DepthExceededError,
    EventSubscriptionRecord,
    GrantExpiredError,
    GrantNotFoundError,
    GrantRevokedError,
    InitiativeGrant,
    InvalidTokenError,
    MediatedRouteRecord,
    PeerCard,
    PeerNotFoundError,
    RegisteredPeer,
    RouteForbiddenError,
    ScopeViolationError,
    build_experimental_capabilities,
    extract_handshake_capability,
)
from fastmcp_bdi.router import ACLRoutePolicy, AllowAllRoutePolicy, BDIRouter, RoutePolicy
from fastmcp_bdi.security import (
    BDIScopeGuardMiddleware,
    BDITokenManager,
    BDITokenVerifier,
    VerifiedGrantClaims,
)
from fastmcp_bdi.store import GrantStore, MemoryGrantStore, RedisGrantStore, SQLiteGrantStore

__version__ = "0.1.0"

__all__ = [
    "ACLRoutePolicy",
    "AllowAllRoutePolicy",
    "BDI_EXPERIMENTAL_KEY",
    "BDI_PROTOCOL_ID",
    "BDIError",
    "BDIHandshakeCapability",
    "BDIRouter",
    "BDIScopeGuardMiddleware",
    "BDITokenManager",
    "BDITokenVerifier",
    "ContractValidationError",
    "DepthExceededError",
    "EventSubscriptionRecord",
    "FastMCPBDI",
    "GrantExpiredError",
    "GrantNotFoundError",
    "GrantRevokedError",
    "GrantStore",
    "InitiativeGrant",
    "InvalidTokenError",
    "MediatedRouteRecord",
    "MemoryGrantStore",
    "PeerCard",
    "PeerNotFoundError",
    "RedisGrantStore",
    "RegisteredPeer",
    "RouteForbiddenError",
    "RoutePolicy",
    "SQLiteGrantStore",
    "ScopeViolationError",
    "VerifiedGrantClaims",
    "__version__",
    "build_experimental_capabilities",
    "extract_handshake_capability",
]
