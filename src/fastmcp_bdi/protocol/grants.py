"""Core Pydantic v2 models for MCP-BDI/1.0 grants, discovery cards, and routing."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal
from uuid import uuid4

import jsonschema
from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, model_validator

from fastmcp_bdi.protocol.errors import ContractValidationError

BDI_PROTOCOL_ID: Literal["mcp-bdi/1.0"] = "mcp-bdi/1.0"
BDI_EXPERIMENTAL_KEY: str = "mcp.bdi"


def _utc_now() -> datetime:
    return datetime.now(UTC)


class InitiativeGrant(BaseModel):
    """Reverse session initiative grant exchanged between MCP-BDI/1.0 peers."""

    model_config = ConfigDict(extra="forbid")

    grant_id: str = Field(
        default_factory=lambda: f"grant_{uuid4().hex[:16]}",
        min_length=4,
        description="Unique grant identifier (bound to JWT jti claim).",
    )
    correlation_id: str = Field(
        default_factory=lambda: f"corr_{uuid4().hex[:16]}",
        min_length=4,
        description="Cross-peer correlation identifier tracking async call trees.",
    )
    issuer_peer_id: str = Field(
        ...,
        min_length=1,
        description="Unique peer_id of the node issuing this reverse grant.",
    )
    subject_peer_id: str | None = Field(
        default=None,
        description="Optional peer_id bound as the sole authorized recipient.",
    )
    callback_uri: AnyHttpUrl = Field(
        ...,
        description="Streamable HTTP MCP endpoint where reverse sessions must connect.",
    )
    access_token: str = Field(
        ...,
        min_length=16,
        description="Signed OAuth/JWT token authorizing reverse session calls.",
    )
    allowed_scopes: list[str] = Field(
        ...,
        min_length=1,
        description="Strict allowlist of MCP tool names permitted during reverse calls.",
    )
    issued_at: datetime = Field(
        default_factory=_utc_now,
        description="UTC timestamp when the grant was issued.",
    )
    expires_at: datetime = Field(
        ...,
        description="UTC timestamp when the grant expires.",
    )
    max_depth: int = Field(
        default=0,
        ge=0,
        description="Anti-transitivity limit (0 = direct callback only; >0 allows sub-delegation).",
    )
    current_depth: int = Field(
        default=0,
        ge=0,
        description="Current delegation hop count.",
    )
    single_use: bool = Field(
        default=False,
        description="If True, grant is automatically revoked after one reverse invocation.",
    )
    expected_output_schema: dict[str, Any] | None = Field(
        default=None,
        description="Optional JSON Schema contract enforced on reverse call arguments.",
    )
    metadata: dict[str, Any] = Field(
        default_factory=dict,
        description="Opaque metadata attached by the issuer or router.",
    )

    @model_validator(mode="after")
    def _validate_depths_and_timestamps(self) -> InitiativeGrant:
        if self.issued_at.tzinfo is None:
            self.issued_at = self.issued_at.replace(tzinfo=UTC)
        if self.expires_at.tzinfo is None:
            self.expires_at = self.expires_at.replace(tzinfo=UTC)
        if self.current_depth > self.max_depth:
            raise ValueError(
                f"current_depth ({self.current_depth}) cannot exceed max_depth ({self.max_depth})."
            )
        if self.expected_output_schema is not None:
            jsonschema.Draft202012Validator.check_schema(self.expected_output_schema)
        return self

    def is_expired(self, now: datetime | None = None) -> bool:
        ref = now or _utc_now()
        if ref.tzinfo is None:
            ref = ref.replace(tzinfo=UTC)
        return ref >= self.expires_at

    def ttl_remaining_seconds(self, now: datetime | None = None) -> int:
        ref = now or _utc_now()
        if ref.tzinfo is None:
            ref = ref.replace(tzinfo=UTC)
        remaining = int((self.expires_at - ref).total_seconds())
        return max(0, remaining)

    def can_subdelegate(self) -> bool:
        return self.current_depth < self.max_depth

    def validate_payload_contract(self, arguments: dict[str, Any]) -> None:
        """Validate reverse call arguments against expected_output_schema if present."""
        if self.expected_output_schema is None:
            return
        try:
            jsonschema.validate(
                instance=arguments,
                schema=self.expected_output_schema,
                cls=jsonschema.Draft202012Validator,
            )
        except jsonschema.ValidationError as exc:
            raise ContractValidationError(
                f"Reverse call payload violated expected_output_schema for grant "
                f"'{self.grant_id}': {exc.message}"
            ) from exc


class PeerCard(BaseModel):
    """Discovery metadata served at /.well-known/mcp-bdi.json."""

    model_config = ConfigDict(extra="forbid")

    protocol: Literal["mcp-bdi/1.0"] = BDI_PROTOCOL_ID
    peer_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    mcp_endpoint: AnyHttpUrl
    supports_reverse_init: bool = True
    supports_handshake_grant: bool = True
    auth_algorithms: list[str] = Field(default_factory=lambda: ["EdDSA", "HS256"])
    jwks_uri: AnyHttpUrl | None = None
    callback_tools: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class BDIHandshakeCapability(BaseModel):
    """Experimental capability block under capabilities.experimental['mcp.bdi']."""

    model_config = ConfigDict(extra="forbid")

    version: Literal["1.0"] = "1.0"
    peer_id: str = Field(..., min_length=1)
    callback_uri: AnyHttpUrl | None = None
    supports_reverse_init: bool = True
    grant: InitiativeGrant | None = None


class RegisteredPeer(BaseModel):
    """Peer registration record stored by a BDIRouter."""

    model_config = ConfigDict(extra="forbid")

    peer_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    mcp_endpoint: AnyHttpUrl
    capabilities: list[str] = Field(default_factory=list)
    registered_at: datetime = Field(default_factory=_utc_now)
    metadata: dict[str, Any] = Field(default_factory=dict)


class MediatedRouteRecord(BaseModel):
    """Ephemeral routing entry mapping a router proxy grant to the original caller grant."""

    model_config = ConfigDict(extra="forbid")

    route_id: str = Field(default_factory=lambda: f"route_{uuid4().hex[:16]}")
    task_id: str = Field(default_factory=lambda: f"task_{uuid4().hex[:16]}")
    correlation_id: str
    caller_peer_id: str
    target_peer_id: str
    target_tool: str
    proxy_grant_id: str
    caller_grant: InitiativeGrant
    default_callback_tool: str
    created_at: datetime = Field(default_factory=_utc_now)
    expires_at: datetime
    status: Literal["accepted", "completed", "failed", "revoked"] = "accepted"
