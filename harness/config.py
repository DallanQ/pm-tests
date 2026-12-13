"""Settings, read once from the environment."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from urllib.parse import urlparse


def _clean_url(value: str) -> str:
    return value.strip().rstrip("/")


@dataclass(frozen=True)
class Settings:
    public_url: str = ""
    auth_mode: str = "none"  # "none" or "oauth"
    oauth_issuer: str = ""
    oauth_audience: str = ""
    oauth_scopes: tuple[str, ...] = ()
    data_dir: str = "data"
    poll_seconds: float = 4.0
    match_mode: str = "tolerant"  # "tolerant" or "strict"; can be switched on the results page
    version: str = "0.1.0"
    extra_allowed_hosts: tuple[str, ...] = field(default_factory=tuple)

    @property
    def public_host(self) -> str:
        return urlparse(self.public_url).netloc if self.public_url else ""

    @property
    def mcp_url(self) -> str:
        return f"{self.public_url}/mcp" if self.public_url else "/mcp"


def load_settings() -> Settings:
    auth_mode = os.environ.get("AUTH_MODE", "none").strip().lower()
    if auth_mode not in {"none", "oauth"}:
        raise ValueError("AUTH_MODE must be 'none' or 'oauth'")
    match_mode = os.environ.get("MATCH_MODE", "tolerant").strip().lower()
    if match_mode not in {"tolerant", "strict"}:
        raise ValueError("MATCH_MODE must be 'tolerant' or 'strict'")
    public_url = _clean_url(os.environ.get("PUBLIC_URL", ""))
    issuer = _clean_url(os.environ.get("OAUTH_ISSUER", ""))
    if auth_mode == "oauth":
        if not issuer:
            raise ValueError("AUTH_MODE=oauth needs OAUTH_ISSUER")
        if not public_url:
            raise ValueError("AUTH_MODE=oauth needs PUBLIC_URL, the address the chat apps will use")
    return Settings(
        public_url=public_url,
        auth_mode=auth_mode,
        oauth_issuer=issuer,
        oauth_audience=os.environ.get("OAUTH_AUDIENCE", "").strip(),
        oauth_scopes=tuple(s for s in os.environ.get("OAUTH_SCOPES", "").split() if s),
        data_dir=os.environ.get("DATA_DIR", "data"),
        poll_seconds=float(os.environ.get("POLL_SECONDS", "4")),
        match_mode=match_mode,
        extra_allowed_hosts=tuple(h.strip() for h in os.environ.get("ALLOWED_HOSTS", "").split(",") if h.strip()),
    )
