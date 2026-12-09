"""Standardized BDI protocol exceptions and JSON-RPC error codes."""

from __future__ import annotations


class BDIError(Exception):
    """Base exception for MCP Bidirectional Initiative (BDI) errors."""

    code: int = -32000
    error_type: str = "BDI_ERROR"

    def __init__(self, message: str, *, code: int | None = None) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code


class InvalidTokenError(BDIError):
    """Raised when a BDI JWT/OAuth token signature, format, or audience is invalid."""

    code = -32001
    error_type = "BDI_INVALID_TOKEN"


class GrantExpiredError(BDIError):
    """Raised when a BDI grant TTL has expired."""

    code = -32002
    error_type = "BDI_GRANT_EXPIRED"


class ScopeViolationError(BDIError):
    """Raised when a caller attempts to invoke a tool outside allowed_scopes."""

    code = -32003
    error_type = "BDI_SCOPE_FORBIDDEN"


class GrantRevokedError(BDIError):
    """Raised when a grant has been revoked or already consumed (single_use)."""

    code = -32004
    error_type = "BDI_GRANT_REVOKED"


class GrantNotFoundError(BDIError):
    """Raised when no grant matches the given grant_id."""

    code = -32005
    error_type = "BDI_GRANT_NOT_FOUND"


class DepthExceededError(BDIError):
    """Raised when sub-delegation exceeds max_depth (anti-transitivity check)."""

    code = -32006
    error_type = "BDI_DEPTH_EXCEEDED"


class ContractValidationError(BDIError):
    """Raised when reverse call arguments violate expected_output_schema."""

    code = -32007
    error_type = "BDI_CONTRACT_VIOLATION"


class RouteForbiddenError(BDIError):
    """Raised when a BDIRouter policy denies communication between peers."""

    code = -32008
    error_type = "BDI_ROUTE_FORBIDDEN"


class PeerNotFoundError(BDIError):
    """Raised when a target peer is not registered in the BDIRouter."""

    code = -32009
    error_type = "BDI_PEER_NOT_FOUND"
