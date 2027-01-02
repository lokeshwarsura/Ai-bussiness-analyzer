"""The HTTP application."""

from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.responses import JSONResponse
from psycopg.errors import QueryCanceled
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from app.analytics.routes import router as analytics_router
from app.assistant.routes import router as assistant_router
from app.core import logs, status
from app.core.config import get_settings
from app.core.db import app_engine
from app.imports.routes import router as imports_router
from app.insights.routes import router as actions_router
from app.metrics.customer_routes import router as customers_router
from app.metrics.marketing_routes import router as marketing_router
from app.metrics.routes import router as metrics_router
from app.organisations.routes import router as organisations_router
from app.reports.routes import router as reports_router

PREFIX = "/api/v1"


def create_app() -> FastAPI:
    settings = get_settings()  # refuse to start with unsafe or missing settings
    logs.set_up()
    published = settings.environment != "production"
    app = FastAPI(
        title="AI Business Analyzer",
        version="0.1.0",
        docs_url=f"{PREFIX}/docs" if published else None,
        redoc_url=None,
        openapi_url=f"{PREFIX}/openapi.json" if published else None,
        generate_unique_id_function=lambda route: route.name,
    )

    @app.middleware("http")
    async def no_shared_caching(request: Request, call_next) -> Response:
        """Company data must never be stored by a proxy or shared cache."""
        response = await call_next(request)
        response.headers.setdefault("Cache-Control", "no-store")
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.exception_handler(OperationalError)
    def took_too_long(_request: Request, problem: OperationalError) -> Response:
        if not isinstance(problem.orig, QueryCanceled):
            raise problem
        reason = "This took too long. Choose a shorter period, or try again later."
        return JSONResponse({"detail": reason}, status_code=503)

    health = APIRouter(tags=["health"])

    @health.get("/health")
    def read_health() -> dict[str, str]:
        with app_engine().connect() as connection:
            connection.execute(text("select 1"))
        return {"status": "ok"}

    @health.get("/status", name="read_status")
    def show_status(response: Response) -> dict[str, str]:
        found = status.read_status()
        if found != "ok":
            response.status_code = 503
        return {"status": found}

    for router in (
        health,
        organisations_router,
        imports_router,
        metrics_router,
        marketing_router,
        customers_router,
        analytics_router,
        actions_router,
        reports_router,
        assistant_router,
    ):
        app.include_router(router, prefix=PREFIX)
    return app


app = create_app()
