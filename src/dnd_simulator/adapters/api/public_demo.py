from __future__ import annotations

import os
import secrets
from collections.abc import Awaitable, Callable

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

MASTER_PATH_PREFIX = "/api/master/"
MUTATING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def public_demo_enabled() -> bool:
    """Public demo mode is on only when DND_PUBLIC_DEMO is exactly "1"."""
    return os.getenv("DND_PUBLIC_DEMO") == "1"


def _bearer_token(request: Request) -> str | None:
    scheme, _, token = request.headers.get("Authorization", "").partition(" ")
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
