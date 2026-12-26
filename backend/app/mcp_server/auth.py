"""Every MCP request needs a bearer token. The token is the only source of identity."""

from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.rate_limit import RateLimiter
from app.db.session_factory import SessionFactory
from app.services import auth


class BearerAuth:
    def __init__(self, app: ASGIApp, sessions: SessionFactory, limiter: RateLimiter) -> None:
        self._app = app
        self._sessions = sessions
        self._limiter = limiter

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        request = Request(scope)
        try:
            user_id = await self._authenticate(request)
        except AppError as error:
            headers = {"WWW-Authenticate": "Bearer"} if error.status_code == 401 else None
            body = {"error": {"code": error.code, "message": error.message}}
            response = JSONResponse(body, status_code=error.status_code, headers=headers)
            await response(scope, receive, send)
            return
        request.state.user_id = user_id
        await self._app(scope, receive, send)

    async def _authenticate(self, request: Request) -> object:
        limit = get_settings().mcp_rate_limit_per_minute
        client = request.client.host if request.client else "unknown"
        scheme, _, token = request.headers.get("authorization", "").partition(" ")
        try:
            if scheme.lower() != "bearer" or not token:
                raise auth.unauthorized()
            async with self._sessions() as session:
                context = await auth.authenticate(session, token.strip())
        except AppError:
            # Only failures count against the address, so guessing is slowed down.
            self._check(f"mcp-denied:{client}", limit)
            raise
        self._check(f"mcp:{context.user_id}", limit)
        return context.user_id

    def _check(self, key: str, limit: int) -> None:
        if not self._limiter.allow(key, limit):
            raise AppError("rate_limited", "Too many requests. Try again in a minute.", 429)
