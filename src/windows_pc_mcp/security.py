"""HTTP security for windows-pc-mcp: bearer auth + IP allowlist (+ CORS preflight)."""
from __future__ import annotations

from starlette.middleware import Middleware
from starlette.responses import Response
from starlette.types import ASGIApp, Receive, Scope, Send

from .desktop_core.infrastructure import (
    AuthKeyMiddleware,
    IPAllowlistMiddleware,
    parse_ip_allowlist,
)

_CORS_HEADERS = [
    (b"access-control-allow-origin", b"*"),
    (b"access-control-allow-methods", b"GET, POST, DELETE, OPTIONS"),
    (b"access-control-allow-headers", b"content-type, authorization, mcp-session-id, mcp-protocol-version, last-event-id"),
]


class OptionsMiddleware:
    """Answer CORS preflight with 204 and attach permissive CORS headers to responses."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] == "OPTIONS":
            await Response(status_code=204, headers={
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Methods": "GET, POST, DELETE, OPTIONS",
                "Access-Control-Allow-Headers": "Content-Type, Authorization, Mcp-Session-Id, MCP-Protocol-Version, Last-Event-ID",
            })(scope, receive, send)
            return

        async def send_with_cors(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers.extend(_CORS_HEADERS)
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, send_with_cors)


def build_middleware(auth_key: str | None, ip_allowlist) -> list[Middleware]:
    """Build the ASGI middleware stack shared by every tool (desktop + browser)."""
    middleware: list[Middleware] = [Middleware(OptionsMiddleware)]
    allow = [x for x in (ip_allowlist or []) if x]
    if allow:
        middleware.append(Middleware(IPAllowlistMiddleware, allowlist=parse_ip_allowlist(allow)))
    if auth_key:
        middleware.append(Middleware(AuthKeyMiddleware, auth_key=auth_key))
    return middleware
