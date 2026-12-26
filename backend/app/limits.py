"""Single-worker rolling request limits. No client-supplied forwarding headers."""

from collections import deque
from math import ceil
from time import monotonic

from mcp.server.transport_security import RequestBodyLimitMiddleware
from starlette.responses import JSONResponse

# Per socket peer, and total per process. Allow a full evaluation run behind one proxy.
LIMITS = {
    "/api/eval/token": (120, 240),
    "/api/auth/signup": (20, 60),
    "/api/auth/login": (30, 90),
    "/api/auth/logout": (120, 240),
    "/api/chat": (240, 360),
}


class PublicLimits:
    def __init__(self, app):
        self.app = app
        self.small = RequestBodyLimitMiddleware(app, 16384)
        self.requests = {path: deque() for path in LIMITS}

    def retry_after(self, path, peer, now):
        queue = self.requests[path]
        while queue and queue[0][0] <= now - 60:
            queue.popleft()
        per_peer, total = LIMITS[path]
        if len(queue) >= total:
            return ceil(queue[0][0] + 60 - now)
        times = [stamp for stamp, client in queue if client == peer]
        if len(times) >= per_peer:
            return ceil(times[0] + 60 - now)
        queue.append((now, peer))
        return 0

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "").rstrip("/")
        if scope["type"] != "http" or scope["method"] != "POST" or path not in LIMITS:
            return await self.app(scope, receive, send)
        peer = (scope.get("client") or ("unknown",))[0]
        wait = self.retry_after(path, peer, monotonic())
        if wait:
            response = JSONResponse(
                {"code": "RATE_LIMITED"},
                429,
                headers={"Retry-After": str(wait), "Cache-Control": "no-store"},
            )
            return await response(scope, receive, send)
        return await self.small(scope, receive, send)
