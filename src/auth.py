"""Role-token auth for privileged AetherMesh endpoints (O-6).

Each privileged role has its own bearer token, read from the environment at
request time. If a role's token is not configured, the endpoint fails closed
(503) instead of falling back to "allow".
"""

from __future__ import annotations

import hmac
import os

from fastapi import Header, HTTPException

ROLE_TOKEN_ENV = {
    "governance_resolver": "AETHERMESH_RESOLVER_TOKEN",
    "warden_operator": "AETHERMESH_OPERATOR_TOKEN",
}


def require_role(role: str):
    env_name = ROLE_TOKEN_ENV[role]

    def dependency(authorization: str | None = Header(default=None)) -> str:
        expected = os.environ.get(env_name, "")
        if len(expected) < 16:
            raise HTTPException(503, f"{role} auth not configured: set {env_name} (16+ chars)")
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(401, "bearer token required")
        supplied = authorization.removeprefix("Bearer ").strip()
        if not hmac.compare_digest(supplied.encode(), expected.encode()):
            raise HTTPException(403, f"{role} role required")
        return role

    return dependency
