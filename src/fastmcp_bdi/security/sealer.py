"""Stateless cryptographic sealing of BDIRouter routes via RFC 7516 JWE (AES-256-GCM)."""

from __future__ import annotations

import os
from datetime import UTC, datetime

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from joserfc import jwe, jwk
from joserfc.errors import JoseError

from fastmcp_bdi.protocol.errors import GrantExpiredError, InvalidTokenError
from fastmcp_bdi.protocol.grants import MediatedRouteRecord


def _derive_256bit_key(secret: str | bytes) -> bytes:
    raw = secret.encode("utf-8") if isinstance(secret, str) else secret
    if len(raw) < 16:
        raise ValueError("Sealing secret must be at least 16 bytes long.")
    hkdf = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=b"fastmcp-bdi-jwe-sealer-v1",
        info=b"bdi-route-a256gcm",
    )
    return hkdf.derive(raw)


class RouteSealer:
    """Encrypts and authenticates MediatedRouteRecord into compact RFC 7516 JWE tokens.

    Enables 100% stateless `BDIRouter` deployments (Cloud Run, Lambda, Kubernetes, or
    zero-Redis single-node setups):
    - The worker peer receives an opaque JWE claim (`bdi_jwe`) inside its signed Proxy Grant.
    - The worker CANNOT decrypt the caller's private URL or original token (AES-256-GCM).
    - Any router replica sharing the same `sealing_secret` can unseal and relay the callback
      even after a cold restart with zero database or Redis state.
    """

    def __init__(self, secret: str | bytes | None = None) -> None:
        key_bytes = _derive_256bit_key(secret) if secret is not None else os.urandom(32)
        self._oct_key = jwk.OctKey.import_key(key_bytes)

    def seal_route(self, route: MediatedRouteRecord) -> str:
        """Encrypt a MediatedRouteRecord into a compact JWE (`alg=dir`, `enc=A256GCM`)."""
        protected = {"alg": "dir", "enc": "A256GCM", "typ": "bdi-route+jwe"}
        plaintext = route.model_dump_json().encode("utf-8")
        return jwe.encrypt_compact(protected, plaintext, self._oct_key)

    def unseal_route(
        self,
        jwe_token: str,
        *,
        expected_proxy_grant_id: str | None = None,
    ) -> MediatedRouteRecord:
        """Decrypt and validate a sealed MediatedRouteRecord JWE."""
        try:
            decrypted = jwe.decrypt_compact(
                jwe_token,
                self._oct_key,
                algorithms=["dir", "A256GCM"],
            )
            route = MediatedRouteRecord.model_validate_json(decrypted.plaintext)
        except (JoseError, ValueError) as exc:
            raise InvalidTokenError(f"Failed to unseal JWE mediated route: {exc}") from exc

        if expected_proxy_grant_id and route.proxy_grant_id != expected_proxy_grant_id:
            raise InvalidTokenError(
                "Unsealed JWE route proxy_grant_id does not match outer JWT jti."
            )

        if datetime.now(UTC) >= route.expires_at or route.caller_grant.is_expired():
            raise GrantExpiredError(
                f"Sealed mediated route for '{route.proxy_grant_id}' has expired."
            )

        return route
