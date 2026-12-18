"""Authenticated Streamable HTTP entry point, used only in the Funnel deployment."""

import re
import secrets
import time
from collections import deque
from pathlib import Path

import uvicorn
from mcp.server.transport_security import TransportSecuritySettings
from starlette.datastructures import Headers
from starlette.responses import Response
from starlette.types import ASGIApp, Receive, Scope, Send

from . import account
from .server import build_server


class BearerGate:
    """One user, one worker. Never trust a client-supplied forwarding header."""

    def __init__(self, app: ASGIApp, key: str):
        if not re.fullmatch(r"[a-f0-9]{64}", key):
            raise ValueError("Expected a 32-byte hexadecimal MCP key.")
        self.app = app
        self.key = key.encode()
        self.requests: deque[float] = deque()

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = Headers(scope=scope).getlist("authorization")
        scheme, _, value = headers[0].partition(" ") if len(headers) == 1 else ("", "", "")
        if scheme.lower() != "bearer" or not secrets.compare_digest(value.encode(), self.key):
            response = Response(status_code=401, headers={"WWW-Authenticate": "Bearer"})
        elif scope["path"] != "/mcp":
            response = Response(status_code=404)
        elif scope["method"] != "POST":
            response = Response(status_code=405, headers={"Allow": "POST"})
        else:
            now = time.monotonic()
            while self.requests and self.requests[0] <= now - 60:
                self.requests.popleft()
            if len(self.requests) < 60:
                self.requests.append(now)
                return await self.app(scope, receive, send)
            response = Response(status_code=429, headers={"Retry-After": "60"})
        await response(scope, receive, send)


def make_app(host: str, key: str) -> ASGIApp:
    if not re.fullmatch(r"[a-z0-9-]+[.][a-z0-9-]+[.]ts[.]net", host):
        raise ValueError("Expected the Tailscale node's full DNS name.")
    security = TransportSecuritySettings(
        allowed_hosts=[host, f"{host}:443", "127.0.0.1:8000"],
        allowed_origins=[f"https://{host}", "https://claude.ai"],
    )
    server = build_server(
        stateless_http=True,
        json_response=True,
        transport_security=security,
        max_request_body_size=262144,
    )
    return BearerGate(server.streamable_http_app(), key)


def main():
    account._token(account.session_path())
    directory = Path("/run/mc")
    app = make_app(
        (directory / "host").read_text().strip(), (directory / "key").read_text().strip()
    )
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=8000,
        proxy_headers=False,
        access_log=False,
        limit_concurrency=32,
        ws="none",
    )


if __name__ == "__main__":
    main()
