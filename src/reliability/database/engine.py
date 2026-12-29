"""Create a lazy PostgreSQL pool and manage its lifetime."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from reliability.config import DatabaseSettings


def create_database_engine(settings: DatabaseSettings) -> AsyncEngine:
    """Return an unconnected engine. The caller owns disposal."""
    return create_async_engine(
        settings.database_url.get_secret_value(),
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout,
        pool_pre_ping=True,
        connect_args={"timeout": settings.db_connect_timeout},
        echo=False,
        hide_parameters=True,
    )


@asynccontextmanager
async def database_engine(settings: DatabaseSettings) -> AsyncIterator[AsyncEngine]:
    """Release the pool after all connection contexts have exited."""
    engine = create_database_engine(settings)
    try:
        yield engine
    finally:
        await engine.dispose()
