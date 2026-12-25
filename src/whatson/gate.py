"""Lets a request through to the MCP server only with a valid credential."""

import asyncio
import logging
import secrets

import jwt
from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from .config import Config

log = logging.getLogger(__name__)


class Gate:
    """Accepts the configured bearer token or a login passed on by Cloudflare Access."""

    def __init__(self, app: ASGIApp, config: Config):
        self.app = app
        self.token = config.mcp_token
        self.audience = config.mcp_access_aud
        self.issuer = f"https://{config.mcp_access_team}"
        self.keys = jwt.PyJWKClient(f"{self.issuer}/cdn-cgi/access/certs", timeout=10)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if await self.allows(Headers(scope=scope)):
            await self.app(scope, receive, send)
            return
        response = JSONResponse(
            {"error": "unauthorized"}, 401, headers={"WWW-Authenticate": "Bearer"}
        )
        await response(scope, receive, send)

    async def allows(self, headers: Headers) -> bool:
        scheme, _, token = headers.get("authorization", "").partition(" ")
        if self.token and scheme.lower() == "bearer":
            if secrets.compare_digest(token.strip().encode(), self.token.encode()):
                return True
        assertion = headers.get("cf-access-jwt-assertion")
        if self.audience and assertion:
            try:
                await asyncio.to_thread(self._verify, assertion)
                return True
            except jwt.PyJWTError as error:
                log.warning("rejected a Cloudflare Access login: %s", type(error).__name__)
        return False

    def _verify(self, assertion: str) -> None:
        jwt.decode(
            assertion,
            self.keys.get_signing_key_from_jwt(assertion).key,
            algorithms=["RS256"],
            audience=self.audience,
            issuer=self.issuer,
            options={"require": ["exp", "iat", "iss", "aud"]},
        )
