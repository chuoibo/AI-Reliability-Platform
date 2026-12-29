from collections.abc import AsyncIterator

import pytest

from reliability.config import DatabaseSettings
from reliability.database.engine import database_engine
from reliability.ingest.adapters.memory import InMemoryEventRepository
from reliability.ingest.adapters.postgres import PostgresEventRepository
from reliability.ingest.ports import EventRepository


@pytest.fixture(params=["memory", pytest.param("postgres", marks=pytest.mark.postgres)])
def storage(request: pytest.FixtureRequest) -> DatabaseSettings | None:
    if request.param == "memory":
        return None
    settings: DatabaseSettings = request.getfixturevalue("migrated_database")
    return settings


@pytest.fixture
async def repository(storage: DatabaseSettings | None) -> AsyncIterator[EventRepository]:
    if storage is None:
        yield InMemoryEventRepository()
        return

    async with database_engine(storage, for_ingest=True) as engine:
        async with engine.begin() as connection:
            await connection.exec_driver_sql("TRUNCATE ingest.events, ingest.runs")
        yield PostgresEventRepository(engine)
