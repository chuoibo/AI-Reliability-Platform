"""Exercise Alembic's actual revision history against a disposable PostgreSQL database."""

import subprocess
from collections.abc import Callable

import pytest
from sqlalchemy import text

from reliability.config import DatabaseSettings
from reliability.database.engine import database_engine

pytestmark = [pytest.mark.anyio, pytest.mark.postgres]


async def test_upgrade_repeat_downgrade_and_drift_detection(
    migrate: Callable[..., str], postgres_database: DatabaseSettings
) -> None:
    assert "0001" in migrate("history")
    migrate("upgrade", "head")
    assert "0001 (head)" in migrate("current")
    migrate("check")

    # Use plain SQL so this test does not depend on the current application tables.
    async with database_engine(postgres_database) as engine, engine.begin() as connection:
        await connection.execute(
            text(
                "INSERT INTO ingest.runs (project_id, workload_id, run_id, task_id, release_id) "
                "VALUES ('p', 'w', 'r', 't', 'v')"
            )
        )
    migrate("upgrade", "head")
    async with database_engine(postgres_database) as engine, engine.begin() as connection:
        assert await connection.scalar(text("SELECT count(*) FROM ingest.runs")) == 1
        await connection.execute(text("DROP INDEX ingest.ix_runs_by_time"))
    with pytest.raises(subprocess.CalledProcessError) as drift:
        migrate("check")
    assert "ix_runs_by_time" in drift.value.output

    migrate("downgrade", "base")
    async with database_engine(postgres_database) as engine, engine.connect() as connection:
        assert await connection.scalar(text("SELECT to_regnamespace('ingest') IS NULL"))
        assert await connection.scalar(text("SELECT count(*) FROM public.alembic_version")) == 0
    migrate("upgrade", "head")
    migrate("check")
    async with database_engine(postgres_database) as engine, engine.connect() as connection:
        assert await connection.scalar(text("SELECT count(*) FROM ingest.runs")) == 0
        assert await connection.scalar(text("SELECT count(*) FROM ingest.events")) == 0
