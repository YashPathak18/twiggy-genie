from fastapi import FastAPI
from sqlalchemy import text

from app.api.errors import register_error_handlers
from app.api.routes import auth, cart, eval_token, profile, restaurants
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.rate_limit import RateLimiter
from app.db.session import get_sessionmaker


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)
    docs = None if settings.app_env == "production" else "/docs"
    app = FastAPI(title="Twiggy Commerce API", docs_url=docs, redoc_url=None)

    app.state.rate_limiter = RateLimiter()
    register_error_handlers(app)
    app.include_router(auth.router)
    app.include_router(eval_token.router)
    app.include_router(profile.router)
    app.include_router(restaurants.router)
    app.include_router(cart.router)

    @app.get("/api/health")
    async def health() -> dict[str, str]:
        async with get_sessionmaker()() as session:
            await session.execute(text("SELECT 1"))
        return {"status": "ok"}

    return app


app = create_app()
