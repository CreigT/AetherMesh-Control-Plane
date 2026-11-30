"""Role-token auth for AetherMesh endpoints (O-6).

Every endpoint except the four /health checks needs a bearer token:

- ``service`` (``AETHERMESH_SERVICE_TOKEN``): evaluate, queue read, gate,
  events, and the job loop. The services also send it to each other.
- ``governance_resolver`` (``AETHERMESH_RESOLVER_TOKEN``): queue resolve.
- ``warden_operator`` (``AETHERMESH_OPERATOR_TOKEN``): Warden thaw.

Tokens are read from the environment at request time. If a role's token is
not configured (or shorter than 16 characters), the endpoint fails closed
(503) instead of falling back to "allow".
"""

from __future__ import annotations

import hmac
import os

from fastapi import Header, HTTPException

MIN_TOKEN_CHARS = 16
ROLE_TOKEN_ENV = {
    "service": "AETHERMESH_SERVICE_TOKEN",
    "governance_resolver": "AETHERMESH_RESOLVER_TOKEN",
    "warden_operator": "AETHERMESH_OPERATOR_TOKEN",
}


def require_role(role: str):
    env_name = ROLE_TOKEN_ENV[role]

    def dependency(authorization: str | None = Header(default=None)) -> str:
        expected = os.environ.get(env_name, "")
        if len(expected) < MIN_TOKEN_CHARS:
            raise HTTPException(503, f"{role} auth not configured: set {env_name} (16+ chars)")
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(401, "bearer token required")
        supplied = authorization.removeprefix("Bearer ").strip()
        if not hmac.compare_digest(supplied.encode(), expected.encode()):
            raise HTTPException(403, f"{role} role required")
        return role

    return dependency


def service_headers() -> dict[str, str]:
    """Authorization header for calls between AetherMesh services.

    With no service token configured, no header is sent; the receiving
    service then refuses the call, and the caller's own fail-closed path
    (deny, no money moves) applies.
    """
    token = os.environ.get(ROLE_TOKEN_ENV["service"], "")
    return {"Authorization": f"Bearer {token}"} if token else {}


SERVICE = require_role("service")
