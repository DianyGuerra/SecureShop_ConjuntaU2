from sqlalchemy import Engine, create_engine

from app.core.config import Settings


def build_engine(config: Settings) -> Engine:
    return create_engine(
        config.database_url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        pool_timeout=5,
        hide_parameters=True,
        connect_args={"connect_timeout": 5},
    )
