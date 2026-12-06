from __future__ import annotations

import os
import re
import secrets
from collections.abc import Awaitable, Callable

from fastapi import HTTPException, Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from dnd_simulator.i18n import _

MASTER_PATH_PREFIX = "/api/master/"
MUTATING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
DEFAULT_WORLD_ALLOWLIST = "sword_vale"
_WORLD_PATH_RE = re.compile(r"/api/master/worlds/([^/]+)")


def public_demo_enabled() -> bool:
    """Public demo mode is on only when DND_PUBLIC_DEMO is exactly "1"."""
    return os.getenv("DND_PUBLIC_DEMO") == "1"


def world_allowlist() -> tuple[str, ...]:
    """World ids playable in public demo mode, in DND_WORLD_ALLOWLIST order (comma-separated, default sword_vale)."""
    raw = os.getenv("DND_WORLD_ALLOWLIST", DEFAULT_WORLD_ALLOWLIST)
    worlds = tuple(world.strip() for world in raw.split(",") if world.strip())
    if not worlds:
        raise ValueError("DND_WORLD_ALLOWLIST names no world")
    return worlds


def require_visible_world(world_id: str) -> None:
    """In public demo mode a world outside the allowlist answers the same 404 as an unknown world."""
    if public_demo_enabled() and world_id not in world_allowlist():
        raise HTTPException(status_code=404, detail=_("World '{}' not found").format(world_id))


def _bearer_token(request: Request) -> str | None:
    scheme, _sep, token = request.headers.get("Authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        return None
    return token


class MasterTokenMiddleware(BaseHTTPMiddleware):
    """In public demo mode, a mutating request under /api/master/ needs DND_MASTER_TOKEN as its bearer token.

    No bearer token answers 401, a wrong one 403. With DND_MASTER_TOKEN unset every such request is refused.
    """

    async def dispatch(self, request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        if (
            request.method in MUTATING_METHODS
            and request.url.path.startswith(MASTER_PATH_PREFIX)
            and public_demo_enabled()
        ):
            presented = _bearer_token(request)
            if presented is None:
                return JSONResponse(
                    status_code=401,
                    content={"detail": "Master token required"},
                    headers={"WWW-Authenticate": "Bearer"},
                )
            expected = os.getenv("DND_MASTER_TOKEN")
            if not expected or not secrets.compare_digest(presented.encode(), expected.encode()):
                return JSONResponse(status_code=403, content={"detail": "Invalid master token"})
        return await call_next(request)


class WorldAllowlistMiddleware(BaseHTTPMiddleware):
    """Applies require_visible_world to every GET under /api/master/worlds/{world_id}, whatever the token."""

    async def dispatch(self, request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        match = _WORLD_PATH_RE.match(request.url.path)
        if request.method == "GET" and match:
            try:
                require_visible_world(match.group(1))
            except HTTPException as refusal:
                return JSONResponse(status_code=refusal.status_code, content={"detail": refusal.detail})
        return await call_next(request)
