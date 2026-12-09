"""Protocol package exports."""

from fastmcp_bdi.protocol.errors import (
    BDIError,
    ContractValidationError,
    DepthExceededError,
    GrantExpiredError,
    GrantNotFoundError,
    GrantRevokedError,
    InvalidTokenError,
    PeerNotFoundError,
    RouteForbiddenError,
    ScopeViolationError,
)
from fastmcp_bdi.protocol.grants import (
    BDI_EXPERIMENTAL_KEY,
    BDI_PROTOCOL_ID,
    BDIHandshakeCapability,
    EventSubscriptionRecord,
    InitiativeGrant,
    MediatedRouteRecord,
    PeerCard,
    RegisteredPeer,
)
from fastmcp_bdi.protocol.handshake import (
    build_experimental_capabilities,
    extract_handshake_capability,
)

__all__ = [
    "BDI_EXPERIMENTAL_KEY",
    "BDI_PROTOCOL_ID",
    "BDIError",
    "BDIHandshakeCapability",
    "ContractValidationError",
    "DepthExceededError",
    "EventSubscriptionRecord",
    "GrantExpiredError",
    "GrantNotFoundError",
    "GrantRevokedError",
    "InitiativeGrant",
    "InvalidTokenError",
    "MediatedRouteRecord",
    "PeerCard",
    "PeerNotFoundError",
    "RegisteredPeer",
    "RouteForbiddenError",
    "ScopeViolationError",
    "build_experimental_capabilities",
    "extract_handshake_capability",
]
