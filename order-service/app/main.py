from functools import partial

import httpx
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import RedirectResponse
from sqlalchemy import Engine, text

from app.api.deps import DB
from app.api.v1.api import api_router
from app.core.config import Settings
from app.core.errors import validation_error
from app.core.lifespan import service_lifespan
from app.db.session import build_engine
from app.middleware.request_id import RequestIdMiddleware
from app.middleware.request_limits import RequestLimits


def create_app(
    config: Settings | None = None,
    *,
    engine: Engine | None = None,
    users_transport: httpx.BaseTransport | None = None,
    products_transport: httpx.BaseTransport | None = None,
) -> FastAPI:
    config = config or Settings()
    if engine is None:
        engine = build_engine(config)
    lifespan = partial(
        service_lifespan,
        engine=engine,
        users_transport=users_transport,
        products_transport=products_transport,
    )
    app = FastAPI(title="SecureShop — Órdenes", version="1.0.0", lifespan=lifespan)
    app.state.config = config
    app.add_middleware(
        RequestLimits, limit=config.request_limit, body_timeout=config.request_body_timeout,
        body_concurrency=config.request_body_concurrency,
    )
    app.add_middleware(RequestIdMiddleware)
    app.add_exception_handler(RequestValidationError, validation_error)
    app.include_router(api_router)

    @app.get("/health", tags=["Health"])
    def health(db: DB):
        db.execute(text("SELECT 1"))
        return {"status": "ok", "service": "order-service"}

    @app.get("/", include_in_schema=False)
    def index():
        return RedirectResponse(app.docs_url)

    return app
