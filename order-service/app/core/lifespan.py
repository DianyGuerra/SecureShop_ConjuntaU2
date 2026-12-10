from contextlib import asynccontextmanager
from ssl import create_default_context

import httpx
from fastapi import FastAPI
from sqlalchemy import Engine
from sqlalchemy.orm import sessionmaker

from app.db.init_db import init_db
from app.middleware.request_id import request_id


def forward_request_id(request: httpx.Request) -> None:
    correlation_id = request_id.get()
    if correlation_id is not None:
        request.headers["X-Request-Id"] = correlation_id


@asynccontextmanager
async def service_lifespan(
    app: FastAPI,
    *,
    engine: Engine,
    users_transport: httpx.BaseTransport | None,
    products_transport: httpx.BaseTransport | None,
):
    config = app.state.config
    options = {
        "timeout": httpx.Timeout(4, connect=2),
        "trust_env": False,
        "follow_redirects": False,
        "limits": httpx.Limits(max_connections=12),
        "verify": create_default_context(cafile=str(config.upstream_ca_file) if config.upstream_ca_file else None),
        "event_hooks": {"request": [forward_request_id]},
    }
    try:
        if engine.dialect.name == "sqlite":
            init_db(engine)
        identity_headers = {}
        if config.orders_identity_key:
            identity_headers["X-Orders-Identity-Key"] = config.orders_identity_key.get_secret_value()
        app.state.sessions = sessionmaker(engine, expire_on_commit=False)
        with (
            httpx.Client(
                base_url=str(config.user_service_url), transport=users_transport, **options,
            ) as users,
            httpx.Client(
                base_url=str(config.product_service_url),
                transport=products_transport,
                headers={"X-Order-Service-Key": config.order_service_key.get_secret_value()},
                **options,
            ) as products,
        ):
            app.state.users = users
            app.state.identity_headers = identity_headers
            app.state.products = products
            yield
    finally:
        engine.dispose()
