
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from mcp.server.transport_security import TransportSecuritySettings
from sqlalchemy import text
from starlette.responses import Response
from starlette.routing import Route

from app.api.errors import register_error_handlers
from app.api.routes import auth, cart, chat, eval_token, orders, profile, restaurants
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.rate_limit import RateLimiter
from app.db.session import get_sessionmaker
from app.db.session_factory import SessionFactory, default_sessions
from app.mcp_server.auth import BearerAuth
from app.mcp_server.server import build_mcp
from app.services.chat import ChatSessions


def _split(value: str) -> list[str]:
    return [part.strip() for part in value.split(",") if part.strip()]


def create_app(sessions: SessionFactory = default_sessions) -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)

    docs = None if settings.app_env == "production" else "/docs"

    mcp = build_mcp(sessions)

    mcp_app = mcp.streamable_http_app(
        streamable_http_path="/mcp",
        stateless_http=True,
        json_response=True,
        max_request_body_size=64_000,
        transport_security=TransportSecuritySettings(
            allowed_hosts=_split(settings.mcp_allowed_hosts),
            allowed_origins=_split(settings.mcp_allowed_origins),
        ),
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        async with mcp.session_manager.run():
            yield

    app = FastAPI(
        title="Twiggy Commerce API",
        docs_url=docs,
        redoc_url=None,
        lifespan=lifespan,
    )

    @app.middleware("http")
    async def security_headers(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        response = await call_next(request)

        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault(
            "Referrer-Policy",
            "strict-origin-when-cross-origin",
        )

        return response

    app.state.rate_limiter = RateLimiter()

    register_error_handlers(app)

    # API routers
    app.include_router(auth.router)
    app.include_router(eval_token.router)
    app.include_router(profile.router)
    app.include_router(restaurants.router)
    app.include_router(cart.router)
    app.include_router(orders.router)

    app.state.chats = ChatSessions()
    app.include_router(chat.router)

    # Root endpoint
    @app.get("/")
    async def root() -> dict[str, str]:
        return {
            "status": "healthy",
            "service": "Twiggy Genie",
            "message": "Backend is running successfully",
            "mcp_endpoint": "/mcp",
            "health_endpoint": "/api/health",
        }

    # Database health check
    @app.get("/api/health")
    async def health() -> dict[str, str]:
        async with get_sessionmaker()() as session:
            await session.execute(text("SELECT 1"))

        return {"status": "ok"}

    # MCP endpoint with bearer authentication
    guarded = BearerAuth(mcp_app, sessions, app.state.rate_limiter)
    app.router.routes.append(Route("/mcp", endpoint=guarded))

    return app


app = create_app()
