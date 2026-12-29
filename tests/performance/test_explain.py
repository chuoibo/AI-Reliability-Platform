"""Inspect the repository's actual selective queries with bound values."""

from typing import Any

import pytest
from sqlalchemy import Select
from sqlalchemy.ext.asyncio import AsyncConnection

from reliability.config import DatabaseSettings
from reliability.database.engine import database_engine
from reliability.ingest.adapters import queries
from reliability.ingest.adapters.mappers import event_params, run_params
from tests.performance.dataset import seed, started

pytestmark = [pytest.mark.performance, pytest.mark.anyio]


def describe(node: dict[str, Any]) -> None:
    print(
        node["Node Type"],
        node.get("Index Name", ""),
        node.get("Scan Direction", ""),
        "rows",
        node["Actual Rows"],
        "hits",
        node["Shared Hit Blocks"],
        "reads",
        node["Shared Read Blocks"],
    )
    assert node["Node Type"] != "Seq Scan"
    for child in node.get("Plans", []):
        describe(child)


async def explain(
    conn: AsyncConnection, statement: Select[Any], params: dict[str, bytes], rows: int
) -> None:
    compiled = statement.params(**params).compile(dialect=conn.dialect)
    assert compiled.positiontup
    args = tuple(compiled.params[name] for name in compiled.positiontup)
    # Prefix only SQLAlchemy-generated SQL. The ID digests and LIMIT remain driver binds.
    result = await conn.exec_driver_sql(
        "EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + str(compiled), args
    )
    report = result.scalar_one()[0]
    print("execution_ms", report["Execution Time"])
    plan = report["Plan"]
    assert plan["Actual Rows"] == rows
    describe(plan)


async def test_plans(migrated_database: DatabaseSettings) -> None:
    async with database_engine(migrated_database) as engine:
        await seed(engine)
        item = started(1273)
        async with engine.connect() as conn:
            print("Event")
            await explain(conn, queries.GET_EVENT, event_params(item.event_key), 1)
            print("History")
            await explain(conn, queries.LIST_EVENTS, run_params(item.run_key), 5)
            print("Latest sequence")
            await explain(conn, queries.LATEST_SEQUENCE, run_params(item.run_key), 1)
