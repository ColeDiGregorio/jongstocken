"""Verifying Cloudflare Access's signed JWT (the Cf-Access-Jwt-Assertion header).

Access signs a token for every request it lets through; the email in it is who signed in.
Checking it means a request that skipped Access (the port exposed by mistake, another
local service proxying to the api) can't pretend to be a player by setting the email
header (decided by Cole 2026-12-03, phase 9).

Keys come from https://<team domain>/cdn-cgi/access/certs and are cached; Cloudflare
rotates them, and an unknown key id triggers a refetch.
"""

from functools import lru_cache
from typing import Any, Protocol

import jwt

JWT_HEADER = "Cf-Access-Jwt-Assertion"


class AccessTokenError(Exception):
    """The token is missing a piece, expired, for another app, or not signed by Access."""


class SigningKeys(Protocol):
    def get_signing_key_from_jwt(self, token: str) -> Any: ...


def issuer(team_domain: str) -> str:
    domain = team_domain.strip().removeprefix("https://").removeprefix("http://").rstrip("/")
    return f"https://{domain}"


class AccessVerifier:
    def __init__(self, team_domain: str, aud: str, keys: SigningKeys | None = None):
        self.issuer = issuer(team_domain)
        self.aud = aud.strip()
        self.keys = keys or jwt.PyJWKClient(
            f"{self.issuer}/cdn-cgi/access/certs", lifespan=3600, timeout=10
        )

    def _claims(self, token: str) -> dict[str, Any]:
        """The token's claims once Access's signature, this app's AUD, the issuer and the
        expiry all check out; otherwise AccessTokenError."""
        try:
            key = self.keys.get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token,
                key.key,
                algorithms=["RS256"],
                audience=self.aud,
                issuer=self.issuer,
                options={"require": ["exp", "iat", "iss", "aud"]},
                leeway=30,
            )
        except (jwt.PyJWTError, jwt.PyJWKClientError) as exc:
            raise AccessTokenError(str(exc)) from exc
        return claims

    def email(self, token: str) -> str:
        """The signed-in email, or AccessTokenError."""
        claims = self._claims(token)
        email = claims.get("email")
        if not isinstance(email, str) or not email.strip():
            raise AccessTokenError("token has no email (service tokens can't play)")
        return email.strip()


@lru_cache
def verifier_for(team_domain: str, aud: str) -> AccessVerifier:
    """One verifier (and key cache) per Access application."""
    return AccessVerifier(team_domain, aud)


# Where Access puts a service token's client ID. Cloudflare's docs disagree, so both are
# read; K4 decodes one real upload token to confirm (context/KALSHI_PLAN.md KX-D4).
SERVICE_CLIENT_CLAIMS = ("common_name", "service_token_id")


def service_client_ids(claims: dict[str, Any]) -> set[str]:
    values = (claims.get(k) for k in SERVICE_CLIENT_CLAIMS)
    return {v.strip() for v in values if isinstance(v, str) and v.strip()}


class ServiceTokenVerifier(AccessVerifier):
    """For the Kalshi upload application (KX-D4): admits Access service tokens only."""

    def client_ids(self, token: str) -> set[str]:
        """The service token's client ID claims, or AccessTokenError. A token with an email
        is a person's, not a service token, and is refused."""
        claims = self._claims(token)
        if isinstance(claims.get("email"), str) and claims["email"].strip():
            raise AccessTokenError("token belongs to a person, not a service token")
        ids = service_client_ids(claims)
        if not ids:
            raise AccessTokenError("token has no service token client ID")
        return ids


@lru_cache
def upload_verifier_for(team_domain: str, aud: str) -> ServiceTokenVerifier:
    """One verifier (and key cache) for the upload application."""
    return ServiceTokenVerifier(team_domain, aud)
