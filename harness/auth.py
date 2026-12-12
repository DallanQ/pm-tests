"""Sign-in checking for the chat-app connection.

The harness never handles passwords. In oauth mode it trusts access tokens
issued by one outside sign-in service (OAUTH_ISSUER): it fetches that service's
public keys and checks each token's signature, issuer, expiry and, if
configured, audience. Tokens must be JWTs.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

import jwt
from jwt import PyJWKClient

from mcp.server.auth.provider import AccessToken, TokenVerifier

from .config import Settings

try:  # the MCP SDK ships with httpx2; fall back to httpx if that is what is installed
    import httpx2 as httpx
except ImportError:  # pragma: no cover
    import httpx

log = logging.getLogger("harness.auth")

_METADATA_PATHS = ("/.well-known/oauth-authorization-server", "/.well-known/openid-configuration")
_ALGORITHMS = ["RS256", "RS384", "RS512", "ES256", "ES384", "PS256", "EdDSA"]


class JwtVerifier(TokenVerifier):
    def __init__(self, settings: Settings):
        self._settings = settings
        self._jwks: PyJWKClient | None = None
        self._metadata: dict[str, Any] | None = None
        self._lock = asyncio.Lock()
        self.last_error: str = ""

    async def _discover(self) -> None:
        async with self._lock:
            if self._jwks is not None:
                return
            issuer = self._settings.oauth_issuer
            async with httpx.AsyncClient(timeout=10, follow_redirects=True) as client:
                for path in _METADATA_PATHS:
                    try:
                        response = await client.get(issuer + path)
                        if response.status_code == 200 and "jwks_uri" in response.json():
                            self._metadata = response.json()
                            break
                    except (httpx.HTTPError, ValueError):
                        continue
            if not self._metadata:
                raise RuntimeError(f"No discovery metadata with a jwks_uri found at {issuer}")
            self._jwks = PyJWKClient(self._metadata["jwks_uri"], cache_keys=True, lifespan=3600)

    @property
    def metadata(self) -> dict[str, Any] | None:
        return self._metadata

    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            await self._discover()
            assert self._jwks is not None and self._metadata is not None
            key = await asyncio.to_thread(self._jwks.get_signing_key_from_jwt, token)
            options = {"require": ["exp", "iss"], "verify_aud": bool(self._settings.oauth_audience)}
            claims = jwt.decode(
                token,
                key.key,
                algorithms=_ALGORITHMS,
                issuer=self._metadata.get("issuer", self._settings.oauth_issuer),
                audience=self._settings.oauth_audience or None,
                options=options,
                leeway=30,
            )
        except Exception as err:  # any failure means "not signed in"
            self.last_error = f"{type(err).__name__}: {err}"
            log.info("token refused: %s", self.last_error)
            return None

        scope = claims.get("scope") or claims.get("scp") or ""
        scopes = scope.split() if isinstance(scope, str) else list(scope)
        audience = claims.get("aud")
        resource = None
        if isinstance(audience, str):
            resource = audience
        elif isinstance(audience, list):
            wanted = self._settings.mcp_url
            resource = wanted if wanted in audience else (audience[0] if audience else None)
        self.last_error = ""
        return AccessToken(
            token=token,
            client_id=str(claims.get("client_id") or claims.get("azp") or "unknown"),
            scopes=scopes,
            expires_at=int(claims.get("exp", time.time())),
            resource=resource,
            subject=str(claims.get("sub") or ""),
            claims={k: claims[k] for k in ("iss", "aud") if k in claims},
        )
