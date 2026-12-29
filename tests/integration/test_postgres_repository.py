"""Transactions, isolation and query shape on a disposable PostgreSQL instance."""

import asyncio
from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from pydantic import SecretStr
from sqlalchemy import event as sql_event
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from reliability.config import DatabaseSettings
from reliability.database.engine import database_engine
from reliability.ingest.adapters import mappers
from reliability.ingest.adapters.postgres import PostgresEventRepository
from reliability.ingest.domain import Event, SourceContext
from reliability.ingest.ports import RepositoryError, RepositoryUnavailable, SaveResult, StoredEvent
from reliability.ingest.schemas import EventV1

pytestmark = [pytest.mark.postgres, pytest.mark.anyio]
NOW = datetime(2026, 12, 29, tzinfo=UTC)
EXAMPLES = Path(__file__).resolve().parents[2] / "contracts/events/v1/examples"


def example(name: str = "rag-started") -> Event:
    data = (EXAMPLES / f"{name}.json").read_bytes()
    return EventV1.model_validate_json(data).to_domain(SourceContext("test", "device"))


@pytest.fixture
async def engine(migrated_database: DatabaseSettings) -> AsyncIterator[AsyncEngine]:
    async with database_engine(migrated_database, for_ingest=True) as pool:
        async with pool.begin() as conn:
            await conn.exec_driver_sql("TRUNCATE ingest.events, ingest.runs")
        yield pool


async def test_run_dates_track_execution_extremes_only(engine: AsyncEngine) -> None:
    repo = PostgresEventRepository(engine)
    label = example("rag-evaluated")
    start = example()
    end = example("rag-completed")
    earlier = start.occurred_at - timedelta(days=1)
    later = end.occurred_at + timedelta(days=1)
    for item, expected in [
        (label, (None, None, None)),
        (end, (None, end.occurred_at, end.occurred_at)),
        (start, (start.occurred_at, end.occurred_at, start.occurred_at)),
        (
            replace(end, event_id="later", occurred_at=later),
            (start.occurred_at, later, start.occurred_at),
        ),
        (replace(start, event_id="earlier", occurred_at=earlier), (earlier, later, earlier)),
        (replace(start, event_id="again"), (earlier, later, earlier)),
        (replace(end, event_id="other"), (earlier, later, earlier)),
        (replace(label, event_id="late"), (earlier, later, earlier)),
    ]:
        assert await repo.save(item, received_at=NOW) == SaveResult.CREATED
        async with engine.connect() as conn:
            dates = await conn.execute(
                text("SELECT first_started_at, last_completed_at, run_at FROM ingest.runs")
            )
            assert dates.one() == expected


async def test_two_pools_serialize_a_hot_run(
    engine: AsyncEngine, migrated_database: DatabaseSettings
) -> None:
    async with database_engine(migrated_database, for_ingest=True) as other:
        pools = (PostgresEventRepository(engine), PostgresEventRepository(other))
        original = example()
        items = [
            replace(original, event_id=str(i), occurred_at=NOW - timedelta(seconds=i))
            for i in range(100)
        ]
        results = await asyncio.gather(
            *(pools[i % 2].save(item, received_at=NOW) for i, item in enumerate(items))
        )
        assert results == [SaveResult.CREATED] * len(items)
        statements = 0

        def count_statements(*_: object) -> None:
            nonlocal statements
            statements += 1

        sql_event.listen(engine.sync_engine, "before_cursor_execute", count_statements)
        history = await pools[0].list_by_run(items[0].run_key)
        assert statements == 1
        assert {record.event for record in history} == set(items)
        assert history == await pools[1].list_by_run(items[0].run_key)
        async with engine.connect() as conn:
            seq = await conn.scalars(
                text("SELECT write_sequence FROM ingest.events ORDER BY write_sequence")
            )
            assert seq.all() == list(range(1, 101))
            assert (
                await conn.scalar(text("SELECT run_at FROM ingest.runs")) == items[-1].occurred_at
            )


async def wait_for_writers(conn: AsyncConnection, count: int) -> None:
    async with asyncio.timeout(5):
        while (
            await conn.scalar(
                text(
                    "SELECT count(*) FROM pg_locks "
                    "WHERE relation='ingest.runs'::regclass AND NOT granted"
                )
            )
            != count
        ):
            await asyncio.sleep(0.01)


@pytest.mark.parametrize("case", ["other-task", "other-run", "duplicate"])
async def test_race_rechecks_event_and_rolls_back_provisional_run(
    engine: AsyncEngine, migrated_database: DatabaseSettings, case: str
) -> None:
    first = example()
    second = {
        "other-task": replace(first, task_id="other"),
        "other-run": replace(first, run_id="other"),
        "duplicate": first,
    }[case]
    async with database_engine(migrated_database, for_ingest=True) as other:
        # Both transactions must miss the first lookup before either can create a run.
        async with engine.begin() as barrier:
            await barrier.exec_driver_sql("LOCK TABLE ingest.runs IN SHARE MODE")
            writes = asyncio.gather(
                PostgresEventRepository(engine).save(first, received_at=NOW),
                PostgresEventRepository(other).save(second, received_at=NOW),
            )
            await wait_for_writers(barrier, 2)
        results = await writes
        rejected = SaveResult.DUPLICATE if case == "duplicate" else SaveResult.EVENT_CONFLICT
        assert set(results) == {SaveResult.CREATED, rejected}
        expected = (first, second)[results.index(SaveResult.CREATED)]
    async with engine.connect() as conn:
        assert await conn.scalar(text("SELECT count(*) FROM ingest.runs")) == 1
    assert await PostgresEventRepository(engine).get_by_key(first.event_key) == StoredEvent(
        expected, NOW
    )


async def test_bind_parameters_and_query_budget(engine: AsyncEngine) -> None:
    statements: list[str] = []
    parameters: list[object] = []

    def capture(_conn: object, _cursor: object, sql: str, values: object, *_: object) -> None:
        statements.append(sql)
        parameters.append(values)

    sql_event.listen(engine.sync_engine, "before_cursor_execute", capture)
    repo = PostgresEventRepository(engine)
    label = example("rag-evaluated")
    assert label.evaluation
    marker = "opaque-marker"
    special = marker + " ' % _ ; () $1 ~1 \x00 " + "試" * 4000
    shapes = []
    for value in (special, "regular"):
        item = replace(
            label,
            context=SourceContext(value, value),
            event_id=value,
            run_id=value,
            workload_id=value,
            release_id=value,
            task_id=value,
            evaluation=replace(label.evaluation, label=value, score=0),
        )
        start = replace(item, event_type=example().event_type, evaluation=None, event_id="start")
        statements.clear()
        assert await repo.save(item, received_at=NOW) is SaveResult.CREATED
        assert len(statements) <= 2
        begin = len(statements)
        assert await repo.save(start, received_at=NOW) is SaveResult.CREATED
        assert len(statements) - begin <= 5
        begin = len(statements)
        assert await repo.save(item, received_at=NOW) is SaveResult.DUPLICATE
        assert len(statements) == begin + 1
        assert await repo.get_by_key(item.event_key) == StoredEvent(item, NOW)
        assert len(statements) == begin + 2
        assert await repo.list_by_run(item.run_key) == (
            StoredEvent(item, NOW),
            StoredEvent(start, NOW),
        )
        assert len(statements) == begin + 3
        assert all(marker not in sql for sql in statements)
        shapes.append(statements.copy())
    assert shapes[0] == shapes[1]
    assert marker in repr(parameters)
    assert not engine.echo and engine.sync_engine.hide_parameters


async def test_refuse_mismatched_original_ids(
    engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = PostgresEventRepository(engine)
    item = example()
    assert await repo.save(item, received_at=NOW) == SaveResult.CREATED
    other = replace(item, context=SourceContext("different", item.context.source_id))
    digest = mappers._digest
    monkeypatch.setattr(
        mappers, "_digest", lambda value: digest("test" if value == "different" else value)
    )
    with pytest.raises(RepositoryError, match="event key"):
        await repo.get_by_key(other.event_key)
    with pytest.raises(RepositoryError, match="run key"):
        await repo.list_by_run(other.run_key)
    with pytest.raises(RepositoryError, match="run key"):
        await repo.save(replace(other, event_id="fresh"), received_at=NOW)
    assert len(await repo.list_by_run(item.run_key)) == 1


@pytest.mark.parametrize("on_update", [True, False])
async def test_atomic_rollback_and_redaction(engine: AsyncEngine, on_update: bool) -> None:
    repo = PostgresEventRepository(engine)
    start = example()
    if on_update:
        assert await repo.save(example("rag-completed"), received_at=NOW) == SaveResult.CREATED
    async with engine.begin() as conn:
        await conn.exec_driver_sql("""
            CREATE FUNCTION ingest.fail_test_write() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                RAISE EXCEPTION 'private-marker' USING ERRCODE = TG_ARGV[0];
            END $$
        """)
        await conn.exec_driver_sql(
            "CREATE TRIGGER fail_update BEFORE UPDATE ON ingest.runs FOR EACH ROW "
            "EXECUTE FUNCTION ingest.fail_test_write('23514')"
            if on_update
            else "CREATE TRIGGER fail_insert BEFORE INSERT ON ingest.events FOR EACH ROW "
            "EXECUTE FUNCTION ingest.fail_test_write('53100')"
        )
    try:
        if on_update:
            with pytest.raises(RepositoryError) as exc:
                await repo.save(start, received_at=NOW)
            assert not isinstance(exc.value, RepositoryUnavailable)
            assert "private-marker" not in str(exc.value)
            assert exc.value.__suppress_context__
        else:
            assert await repo.save(start, received_at=NOW) == SaveResult.CAPACITY_EXCEEDED
        assert await repo.get_by_key(start.event_key) is None
        async with engine.connect() as conn:
            assert await conn.scalar(text("SELECT count(*) FROM ingest.runs")) == int(on_update)
            assert await conn.scalar(text("SELECT count(*) FROM ingest.events")) == int(on_update)
    finally:
        async with engine.begin() as conn:
            await conn.exec_driver_sql("DROP FUNCTION ingest.fail_test_write() CASCADE")
    assert await repo.save(start, received_at=NOW) == SaveResult.CREATED


async def test_lock_timeout_cancellation_and_pool_recovery(
    engine: AsyncEngine, migrated_database: DatabaseSettings
) -> None:
    item = example()
    settings = migrated_database.model_copy(
        update={"db_lock_timeout": 0.05, "db_pool_timeout": 0.1}
    )
    async with database_engine(settings, for_ingest=True) as limited:
        repo = PostgresEventRepository(limited)
        async with engine.begin() as barrier:
            await barrier.exec_driver_sql("LOCK TABLE ingest.runs IN SHARE MODE")
            with pytest.raises(RepositoryUnavailable):
                await repo.save(item, received_at=NOW)
            writer = asyncio.create_task(
                PostgresEventRepository(engine).save(item, received_at=NOW)
            )
            await wait_for_writers(barrier, 1)
            writer.cancel()
            with pytest.raises(asyncio.CancelledError):
                await writer
        async with limited.connect(), limited.connect():
            with pytest.raises(RepositoryUnavailable):
                await repo.get_by_key(item.event_key)
        assert await repo.get_by_key(item.event_key) is None
        assert await repo.save(item, received_at=NOW) == SaveResult.CREATED


async def test_invalid_timestamp_fails_before_checkout(engine: AsyncEngine) -> None:
    repo = PostgresEventRepository(engine)
    with pytest.raises(ValueError, match="timezone"):
        await repo.save(example(), received_at=NOW.replace(tzinfo=None))


@pytest.mark.parametrize("code", ["57014", "40001", "40P01", "08006"])
async def test_transient_commit_failure_is_not_acknowledged_or_retried(
    engine: AsyncEngine, code: str
) -> None:
    class SimulatedFailure(Exception):
        sqlstate = code

    commits = 0

    def fail(_connection: object) -> None:
        nonlocal commits
        commits += 1
        raise DBAPIError(None, None, SimulatedFailure("private-marker"))

    sql_event.listen(engine.sync_engine, "commit", fail)
    with pytest.raises(RepositoryUnavailable) as exc:
        await PostgresEventRepository(engine).save(example(), received_at=NOW)
    assert "private-marker" not in str(exc.value)
    assert commits == 1


async def test_driver_connection_failure_redacts_database(
    migrated_database: DatabaseSettings,
) -> None:
    missing = SecretStr(migrated_database.database_url.get_secret_value() + "_private_marker")
    config = migrated_database.model_copy(update={"database_url": missing})
    async with database_engine(config, for_ingest=True) as pool:
        with pytest.raises(RepositoryError) as exc:
            await PostgresEventRepository(pool).get_by_key(example().event_key)
        assert "private_marker" not in str(exc.value)


async def test_statement_timeout_rolls_back_and_recovers(
    engine: AsyncEngine, migrated_database: DatabaseSettings
) -> None:
    settings = migrated_database.model_copy(
        update={"db_lock_timeout": 0.05, "db_statement_timeout": 0.2}
    )
    async with engine.begin() as conn:
        await conn.exec_driver_sql("""
            CREATE FUNCTION ingest.slow_write() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                PERFORM pg_sleep(3);
                RETURN NEW;
            END $$
        """)
        await conn.exec_driver_sql(
            "CREATE TRIGGER slow_write BEFORE INSERT ON ingest.events FOR EACH ROW "
            "EXECUTE FUNCTION ingest.slow_write()"
        )
    async with database_engine(settings, for_ingest=True) as pool:
        repo = PostgresEventRepository(pool)
        try:
            with pytest.raises(RepositoryUnavailable):
                await repo.save(example(), received_at=NOW)
        finally:
            async with engine.begin() as conn:
                await conn.exec_driver_sql("DROP FUNCTION ingest.slow_write() CASCADE")
        async with engine.connect() as conn:
            assert await conn.scalar(text("SELECT count(*) FROM ingest.runs")) == 0
        assert await repo.save(example(), received_at=NOW) == SaveResult.CREATED
