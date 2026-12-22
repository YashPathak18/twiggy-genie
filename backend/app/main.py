from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.logging import configure_logging
from app.db.session import get_sessionmaker


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)
    docs = None if settings.app_env == "production" else "/docs"
    app = FastAPI(title="Twiggy Commerce API", docs_url=docs, redoc_url=None)

    @app.exception_handler(AppError)
    async def handle_app_error(_: Request, error: AppError) -> JSONResponse:
        body = {"error": {"code": error.code, "message": error.message}}
        return JSONResponse(body, status_code=error.status_code)

    @app.get("/api/health")
    async def health() -> dict[str, str]:
        async with get_sessionmaker()() as session:
            await session.execute(text("SELECT 1"))
        return {"status": "ok"}

    return app


app = create_app()
