"""Helpers for encoding and extracting MCP-BDI capabilities during MCP initialize."""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError

from fastmcp_bdi.protocol.grants import (
    BDI_EXPERIMENTAL_KEY,
    BDIHandshakeCapability,
    InitiativeGrant,
)


def build_experimental_capabilities(
    peer_id: str,
    callback_uri: str | None = None,
    grant: InitiativeGrant | None = None,
) -> dict[str, dict[str, Any]]:
    """Build the experimental capabilities dict for FastMCP / MCP initialize."""
    cap = BDIHandshakeCapability(
        peer_id=peer_id,
        callback_uri=callback_uri,  # type: ignore[arg-type]
        supports_reverse_init=True,
        grant=grant,
    )
    return {BDI_EXPERIMENTAL_KEY: cap.model_dump(mode="json", exclude_none=True)}


def extract_handshake_capability(
    experimental: dict[str, Any] | None,
) -> BDIHandshakeCapability | None:
    """Safely extract BDIHandshakeCapability from MCP initialize experimental capabilities.

    Returns None when absent or if connected by a standard non-BDI MCP client
    (Graceful Degradation).
    """
    if not experimental or BDI_EXPERIMENTAL_KEY not in experimental:
        return None
    raw = experimental[BDI_EXPERIMENTAL_KEY]
    if not isinstance(raw, dict):
        return None
    try:
        return BDIHandshakeCapability.model_validate(raw)
    except ValidationError:
        return None
