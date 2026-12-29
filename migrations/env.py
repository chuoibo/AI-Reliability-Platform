"""Run schema changes explicitly, separately from FastAPI startup."""

import asyncio

from alembic import context
from sqlalchemy.engine import Connection

from reliability.config import DatabaseSettings
from reliability.database.engine import database_engine
from reliability.database.metadata import metadata
from reliability.ingest.adapters import tables  # noqa: F401 - register ingest tables


def run_migrations(connection: Connection | None = None) -> None:
    context.configure(
        connection=connection,
        dialect_name="postgresql",
        literal_binds=connection is None,
        version_table_schema="public",
        target_metadata=metadata,
        include_schemas=True,
        include_name=lambda name, kind, _: kind != "schema" or name == "ingest",
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_online() -> None:
    async with database_engine(DatabaseSettings()) as engine, engine.connect() as connection:
        await connection.run_sync(run_migrations)


if context.is_offline_mode():
    run_migrations()
else:
    asyncio.run(run_online())
