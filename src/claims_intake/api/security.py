"""Authentication seam (Step 27).

SINGLE-REVIEWER MODE: there is no login today. ``get_current_user`` returns a fixed
reviewer. This is deliberately the *only* place authentication lives, so adding real
auth later (JWT, OAuth, session cookies) is a change to this one function — every
endpoint already receives a ``User`` (with a role) via dependency injection, so
per-endpoint role checks can be layered on without touching business logic.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Role(str, Enum):
    REVIEWER = "reviewer"
    ADMIN = "admin"


@dataclass
class User:
    username: str
    role: Role


# The default identity used while the prototype runs without a login.
DEFAULT_REVIEWER = User(username="reviewer", role=Role.REVIEWER)


def get_current_user() -> User:
    """FastAPI dependency. Returns the current reviewer.

    To add real auth later: validate a token/session here and return the resolved
    ``User``; raise ``fastapi.HTTPException(401)`` when unauthenticated. Endpoints and
    the role model stay unchanged.
    """
    return DEFAULT_REVIEWER


def require_role(*allowed: Role):
    """Dependency factory for future role-gated endpoints (unused while single-user)."""
    def _dep() -> User:
        user = get_current_user()
        # In single-reviewer mode every check passes; the structure is ready for later.
        if allowed and user.role not in allowed and user.role != Role.ADMIN:
            from fastapi import HTTPException
            raise HTTPException(status_code=403, detail="insufficient role")
        return user
    return _dep


def api_key_is_valid(provided: str | None) -> bool:
    """Return True if API-key auth is disabled, or the provided key matches.

    Auth is disabled (returns True) when ``CLAIMS_API_KEY`` is unset — the prototype's
    single-reviewer default. The FastAPI wiring for the header lives in app.py.
    """
    from claims_intake.config import get_settings
    key = get_settings().api_key
    return (not key) or (provided == key)
