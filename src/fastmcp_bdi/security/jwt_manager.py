"""Native JWT (EdDSA / RS256 / HS256) and pluggable JWKS / external OAuth token manager."""

from __future__ import annotations

import base64
import hashlib
import os
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey

from fastmcp_bdi.protocol.errors import GrantExpiredError, InvalidTokenError


@dataclass(slots=True)
class VerifiedGrantClaims:
    """Normalized claims extracted from a verified BDI JWT or external OAuth token."""

    grant_id: str
    issuer: str
    subject: str | None
    audience: str | list[str] | None
    scopes: list[str]
    expires_at: datetime
    issued_at: datetime
    correlation_id: str
    max_depth: int = 0
    current_depth: int = 0
    single_use: bool = False
    is_bdi_grant: bool = True
    raw_claims: dict[str, Any] = field(default_factory=dict)


ExternalTokenVerifier = Callable[[str], Awaitable[VerifiedGrantClaims | None]]


def _b64url_uint(val: int, length: int) -> str:
    return base64.urlsafe_b64encode(val.to_bytes(length, "big")).rstrip(b"=").decode("ascii")


def _b64url_bytes(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


class BDITokenManager:
    """Issues and verifies BDI OAuth/JWT tokens with EdDSA, RS256, HS256, or external JWKS."""

    def __init__(
        self,
        *,
        algorithm: str = "EdDSA",
        signing_key: Any = None,
        verification_key: Any = None,
        key_id: str | None = None,
        expected_audience: str | None = None,
        jwks_url: str | None = None,
        external_verifier: ExternalTokenVerifier | None = None,
        leeway_seconds: int = 0,
    ) -> None:
        self.algorithm = algorithm
        self.key_id = key_id or f"bdi-key-{uuid4().hex[:8]}"
        self.expected_audience = expected_audience
        self.leeway_seconds = leeway_seconds
        self._external_verifier = external_verifier
        self._jwk_client = jwt.PyJWKClient(jwks_url) if jwks_url else None

        if (
            signing_key is None
            and verification_key is None
            and not jwks_url
            and not external_verifier
        ):
            # Zero-config secure default: ephemeral Ed25519 keypair
            priv = Ed25519PrivateKey.generate()
            self.algorithm = "EdDSA"
            self._signing_key: Any = priv
            self._verification_key: Any = priv.public_key()
        else:
            self._signing_key = signing_key
            if verification_key is not None:
                self._verification_key = verification_key
            elif isinstance(signing_key, Ed25519PrivateKey):
                self._verification_key = signing_key.public_key()
            elif hasattr(signing_key, "public_key"):
                self._verification_key = signing_key.public_key()
            else:
                # Symmetric secret (HS256/HS384/HS512)
                self._verification_key = signing_key

    @classmethod
    def with_generated_ed25519(
        cls,
        *,
        expected_audience: str | None = None,
        key_id: str | None = None,
    ) -> BDITokenManager:
        """Create a token manager backed by a fresh Ed25519 asymmetric keypair."""
        priv = Ed25519PrivateKey.generate()
        return cls(
            algorithm="EdDSA",
            signing_key=priv,
            verification_key=priv.public_key(),
            key_id=key_id,
            expected_audience=expected_audience,
        )

    @classmethod
    def from_ed25519_pem_file(
        cls,
        path: str | Path,
        *,
        expected_audience: str | None = None,
        key_id: str | None = None,
    ) -> BDITokenManager:
        """Load an Ed25519 keypair from disk, or atomically generate and persist one (0600)."""
        pem_path = Path(path)
        if pem_path.exists():
            pem_bytes = pem_path.read_bytes()
            loaded_key = serialization.load_pem_private_key(pem_bytes, password=None)
            if not isinstance(loaded_key, Ed25519PrivateKey):
                raise ValueError(f"Key at '{pem_path}' is not an Ed25519 private key.")
            priv = loaded_key
        else:
            pem_path.parent.mkdir(parents=True, exist_ok=True)
            priv = Ed25519PrivateKey.generate()
            pem_bytes = priv.private_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PrivateFormat.PKCS8,
                encryption_algorithm=serialization.NoEncryption(),
            )
            tmp_path = pem_path.with_suffix(f"{pem_path.suffix}.tmp")
            fd = os.open(tmp_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            try:
                os.write(fd, pem_bytes)
            finally:
                os.close(fd)
            tmp_path.replace(pem_path)

        pub = priv.public_key()
        raw_pub = pub.public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )
        derived_kid = key_id or f"bdi-ed25519-{hashlib.sha256(raw_pub).hexdigest()[:12]}"
        return cls(
            algorithm="EdDSA",
            signing_key=priv,
            verification_key=pub,
            key_id=derived_kid,
            expected_audience=expected_audience,
        )

    @classmethod
    def with_shared_secret(
        cls,
        secret: str | bytes,
        *,
        expected_audience: str | None = None,
        algorithm: str = "HS256",
    ) -> BDITokenManager:
        """Create a symmetric HMAC token manager (require >= 32 bytes for RFC 7518)."""
        secret_bytes = secret.encode("utf-8") if isinstance(secret, str) else secret
        if len(secret_bytes) < 32:
            raise ValueError("HMAC shared secret must be at least 32 bytes long.")
        return cls(
            algorithm=algorithm,
            signing_key=secret_bytes,
            verification_key=secret_bytes,
            expected_audience=expected_audience,
        )

    def sign_grant_token(
        self,
        *,
        grant_id: str,
        issuer_peer_id: str,
        allowed_scopes: list[str],
        issued_at: datetime,
        expires_at: datetime,
        correlation_id: str,
        subject_peer_id: str | None = None,
        audience: str | None = None,
        max_depth: int = 0,
        current_depth: int = 0,
        single_use: bool = False,
        extra_claims: dict[str, Any] | None = None,
    ) -> str:
        """Mint a signed JWT representing a BDI InitiativeGrant."""
        if self._signing_key is None:
            raise InvalidTokenError("This BDITokenManager has no signing_key configured.")

        payload: dict[str, Any] = {
            "iss": issuer_peer_id,
            "aud": audience or issuer_peer_id,
            "jti": grant_id,
            "iat": int(issued_at.timestamp()),
            "exp": int(expires_at.timestamp()),
            "scope": " ".join(allowed_scopes),
            "bdi": True,
            "bdi_corr": correlation_id,
            "bdi_max_depth": max_depth,
            "bdi_depth": current_depth,
            "bdi_su": single_use,
        }
        if subject_peer_id:
            payload["sub"] = subject_peer_id
        if extra_claims:
            for k, v in extra_claims.items():
                if k not in payload:
                    payload[k] = v

        headers = {"kid": self.key_id, "typ": "at+jwt"}
        return jwt.encode(
            payload,
            self._signing_key,
            algorithm=self.algorithm,
            headers=headers,
        )

    async def verify_token(
        self,
        token: str,
        *,
        expected_audience: str | None = None,
    ) -> VerifiedGrantClaims:
        """Verify signature, expiration, and audience of a BDI JWT or external OAuth token."""
        if self._external_verifier is not None:
            ext = await self._external_verifier(token)
            if ext is not None:
                if datetime.now(UTC) >= ext.expires_at:
                    raise GrantExpiredError(f"Grant '{ext.grant_id}' token has expired.")
                return ext

        aud_to_check = expected_audience or self.expected_audience

        try:
            if self._jwk_client is not None:
                key = self._jwk_client.get_signing_key_from_jwt(token).key
                algorithms = ["EdDSA", "RS256", "RS384", "RS512", "ES256"]
            elif self._verification_key is not None:
                key = self._verification_key
                algorithms = [self.algorithm]
            else:
                raise InvalidTokenError(
                    "No verification key, JWKS URL, or external verifier configured."
                )

            decode_options = {"require": ["exp", "iat"]}
            if aud_to_check is None:
                decode_options["verify_aud"] = False

            claims = jwt.decode(
                token,
                key=key,
                algorithms=algorithms,
                audience=aud_to_check,
                leeway=self.leeway_seconds,
                options=decode_options,
            )
        except jwt.ExpiredSignatureError as exc:
            raise GrantExpiredError("BDI grant JWT has expired.") from exc
        except jwt.InvalidTokenError as exc:
            raise InvalidTokenError(f"Invalid BDI JWT token: {exc}") from exc

        raw_scope = claims.get("scope", "")
        if isinstance(raw_scope, str):
            scopes = [s for s in raw_scope.split() if s]
        elif isinstance(raw_scope, list):
            scopes = [str(s) for s in raw_scope if s]
        else:
            scopes = []

        exp_dt = datetime.fromtimestamp(float(claims["exp"]), tz=UTC)
        iat_dt = datetime.fromtimestamp(float(claims["iat"]), tz=UTC)

        return VerifiedGrantClaims(
            grant_id=str(claims.get("jti") or claims.get("grant_id") or ""),
            issuer=str(claims.get("iss") or ""),
            subject=str(claims["sub"]) if claims.get("sub") is not None else None,
            audience=claims.get("aud"),
            scopes=scopes,
            expires_at=exp_dt,
            issued_at=iat_dt,
            correlation_id=str(claims.get("bdi_corr") or claims.get("correlation_id") or ""),
            max_depth=int(claims.get("bdi_max_depth", 0)),
            current_depth=int(claims.get("bdi_depth", 0)),
            single_use=bool(claims.get("bdi_su", False)),
            is_bdi_grant=bool(claims.get("bdi", False) or claims.get("jti")),
            raw_claims=claims,
        )

    def export_jwks(self) -> dict[str, Any]:
        """Export public verification key as RFC 7517 JWKS (empty keys list for symmetric HS*)."""
        pub = self._verification_key
        if isinstance(pub, Ed25519PublicKey):
            raw_bytes = pub.public_bytes(
                encoding=serialization.Encoding.Raw,
                format=serialization.PublicFormat.Raw,
            )
            return {
                "keys": [
                    {
                        "kty": "OKP",
                        "crv": "Ed25519",
                        "alg": "EdDSA",
                        "use": "sig",
                        "kid": self.key_id,
                        "x": _b64url_bytes(raw_bytes),
                    }
                ]
            }
        if isinstance(pub, RSAPublicKey):
            nums = pub.public_numbers()
            key_bytes = (nums.n.bit_length() + 7) // 8
            exp_bytes = (nums.e.bit_length() + 7) // 8
            return {
                "keys": [
                    {
                        "kty": "RSA",
                        "alg": self.algorithm,
                        "use": "sig",
                        "kid": self.key_id,
                        "n": _b64url_uint(nums.n, key_bytes),
                        "e": _b64url_uint(nums.e, exp_bytes),
                    }
                ]
            }
        return {"keys": []}
