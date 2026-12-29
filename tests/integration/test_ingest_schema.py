"""Check the migrated schema and its guarantees independently of the future repository."""

import hashlib
from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import pytest
from sqlalchemy import Connection, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection

from reliability.config import DatabaseSettings
from reliability.database.engine import database_engine
from reliability.ingest.adapters.tables import events, runs

pytestmark = [pytest.mark.anyio, pytest.mark.postgres]
NOW = datetime(2026, 12, 29, 0, 0, 1, 123456, tzinfo=UTC)
RUN = dict(project_id="p", workload_id="w", run_id="r", task_id="t", release_id="v")


@pytest.fixture(scope="module")
def migrated(migrate: Callable[..., str]) -> None:
    migrate("upgrade", "head")


@pytest.fixture
async def db(migrated: None, postgres_database: DatabaseSettings) -> AsyncIterator[AsyncConnection]:
    async with database_engine(postgres_database) as engine, engine.connect() as connection:
        # Closing the connection rolls back this test's uncommitted writes.
        yield connection


async def add_run(db: AsyncConnection, **ids: str) -> dict[str, bytes]:
    result = await db.execute(
        runs.insert()
        .values(**(RUN | ids))
        .returning(runs.c.project_key, runs.c.workload_key, runs.c.run_key)
    )
    return dict(result.mappings().one())


def event(keys: dict[str, bytes], **changes: Any) -> dict[str, Any]:
    return {
        **keys,
        "source_id": "s",
        "event_id": "e",
        "schema_version": 1,
        "event_type": "run.started",
        "occurred_at": NOW,
        "received_at": NOW,
        "write_sequence": 1,
        "payload": {},
        **changes,
    }


def inspect_schema(connection: Connection) -> None:
    inspector = inspect(connection)
    assert set(inspector.get_table_names(schema="ingest")) == {"runs", "events"}
    run_key = ["project_key", "workload_key", "run_key"]
    event_key = ["project_key", "source_key", "event_key"]
    timestamps = {"first_started_at", "last_completed_at", "run_at"}
    run_columns = {
        **dict.fromkeys([*RUN, *run_key, "release_key"], "BYTEA"),
        **dict.fromkeys(timestamps, "TIMESTAMP WITH TIME ZONE"),
    }
    event_columns = {
        **dict.fromkeys([*run_key, *event_key, "event_id", "source_id"], "BYTEA"),
        "schema_version": "SMALLINT",
        "event_type": "TEXT",
        "write_sequence": "BIGINT",
        "occurred_at": "TIMESTAMP WITH TIME ZONE",
        "received_at": "TIMESTAMP WITH TIME ZONE",
        "payload": "JSONB",
    }
    for table, key in (("runs", run_key), ("events", event_key)):
        assert inspector.get_pk_constraint(table, schema="ingest")["constrained_columns"] == key
        columns = inspector.get_columns(table, schema="ingest")
        types = {c["name"]: c["type"].compile(dialect=connection.dialect) for c in columns}
        assert types == (run_columns if table == "runs" else event_columns)
        assert {c["name"] for c in columns if c["nullable"]} == (
            timestamps if table == "runs" else set()
        )
        assert {c["name"] for c in columns if c.get("computed", {}).get("persisted")} == (
            {*run_key, "release_key", "run_at"} if table == "runs" else {"source_key", "event_key"}
        )
    (fk,) = inspector.get_foreign_keys("events", schema="ingest")
    assert fk["constrained_columns"] == fk["referred_columns"] == run_key
    assert fk["referred_schema"] == "ingest" and fk["referred_table"] == "runs"
    assert fk["options"]["ondelete"] == "RESTRICT"
    (sequence,) = inspector.get_unique_constraints("events", schema="ingest")
    assert sequence["column_names"] == [*run_key, "write_sequence"]
    indexes = {
        index["name"]: index["column_names"]
        for index in inspector.get_indexes("runs", schema="ingest")
    }
    assert indexes == {
        "ix_runs_by_time": ["project_key", "workload_key", "run_at", "run_key"],
        "ix_runs_by_release_time": [
            "project_key",
            "workload_key",
            "release_key",
            "run_at",
            "run_key",
        ],
    }


async def test_migrated_schema(db: AsyncConnection) -> None:
    await db.run_sync(inspect_schema)


async def test_task_retries_project_and_workload_isolation(db: AsyncConnection) -> None:
    first = await add_run(db)
    other = await add_run(db, project_id="other")
    batch = await add_run(db, workload_id="batch")
    retry = await add_run(db, run_id="retry")
    await db.execute(
        events.insert(),
        [
            event(first),
            event(other),
            event(batch, event_id="batch"),
            event(retry, event_id="retry"),
            event(first, source_id="other", write_sequence=2),
        ],
    )
    assert await db.scalar(text("SELECT count(*) FROM ingest.runs")) == 4
    assert await db.scalar(text("SELECT count(*) FROM ingest.events")) == 5
    with pytest.raises(IntegrityError, match="pk_runs"):
        await add_run(db, task_id="other")


async def test_event_identity_is_independent_of_the_run(db: AsyncConnection) -> None:
    first = await add_run(db)
    retry = await add_run(db, run_id="retry")
    await db.execute(events.insert().values(**event(first)))
    with pytest.raises(IntegrityError, match="pk_events"):
        await db.execute(events.insert().values(**event(retry)))


async def test_history_requires_distinct_sequence_numbers(db: AsyncConnection) -> None:
    keys = await add_run(db)
    await db.execute(events.insert().values(**event(keys)))
    with pytest.raises(IntegrityError, match="uq_events_run_sequence"):
        await db.execute(events.insert().values(**event(keys, event_id="next")))


@pytest.mark.parametrize("key", ["project_key", "workload_key", "run_key"])
async def test_event_cannot_reference_an_unrelated_run(db: AsyncConnection, key: str) -> None:
    keys = await add_run(db)
    keys[key] = bytes(32)
    with pytest.raises(IntegrityError, match="fk_events_runs"):
        await db.execute(events.insert().values(**event(keys)))


async def test_referenced_run_cannot_be_deleted(db: AsyncConnection) -> None:
    keys = await add_run(db)
    await db.execute(events.insert().values(**event(keys)))
    with pytest.raises(IntegrityError, match="fk_events_runs"):
        await db.execute(runs.delete())


@pytest.mark.parametrize(
    ("change", "constraint"),
    [
        ({"schema_version": 2}, "ck_events_schema_version"),
        ({"event_type": "other"}, "ck_events_event_type"),
        ({"write_sequence": 0}, "ck_events_write_sequence"),
        ({"event_id": ""}, "ck_events_event_id"),
        ({"source_id": ""}, "ck_events_source_id"),
        ({"payload": []}, "ck_events_payload"),
        ({"payload": "not an object"}, "ck_events_payload"),
        ({"payload": {"extra": True}}, "ck_events_payload"),
        ({"event_type": "run.completed"}, "ck_events_payload"),
        (
            {"event_type": "evaluation.recorded", "payload": {"evaluation": None}},
            "ck_events_payload",
        ),
        ({"event_type": "run.completed", "payload": {"execution": []}}, "ck_events_payload"),
        (
            {"event_type": "evaluation.recorded", "payload": {"evaluation": {}, "execution": {}}},
            "ck_events_payload",
        ),
    ],
)
async def test_event_checks(db: AsyncConnection, change: dict[str, Any], constraint: str) -> None:
    keys = await add_run(db)
    with pytest.raises(IntegrityError, match=constraint):
        await db.execute(events.insert().values(**event(keys, **change)))


@pytest.mark.parametrize("name", list(RUN))
async def test_nonempty_run_identifiers(db: AsyncConnection, name: str) -> None:
    with pytest.raises(IntegrityError, match=f"ck_runs_{name}"):
        await add_run(db, **{name: ""})


async def test_full_length_ids_and_exact_computed_keys(db: AsyncConnection) -> None:
    long_id = "é\x00" + "".join(str(i) for i in range(1500))
    keys = await add_run(db, run_id=long_id, release_id="Đợt 1")
    await db.execute(events.insert().values(**event(keys, event_id=long_id)))
    run = (await db.execute(select(runs))).one()
    record = (await db.execute(select(events))).one()
    assert run.run_id == record.event_id == long_id
    for item, names in [
        (run, ["project", "workload", "run", "release"]),
        (record, ["source", "event"]),
    ]:
        for name in names:
            identifier = getattr(item, f"{name}_id")
            assert getattr(item, f"{name}_key") == hashlib.sha256(identifier.encode()).digest()


async def test_execution_time_is_separate_from_event_history(db: AsyncConnection) -> None:
    keys = await add_run(db)
    label = {
        "evaluation": {
            "kind": "ai_quality",
            "source": "human",
            "evaluator_version": "v1",
            "metric_name": "groundedness",
            "evaluated_at": NOW.isoformat(),
            "status": "known",
            "label": "Đạt\x00~1",
            "score": 0,
            "unit": "ratio",
        }
    }
    first = event(keys, event_type="evaluation.recorded", payload=label)
    await db.execute(events.insert().values(**first))
    assert await db.scalar(select(runs.c.run_at)) is None
    completed = event(
        keys,
        event_type="run.completed",
        event_id="done",
        write_sequence=2,
        payload={"execution": {"status": "success", "duration_ms": 8}},
    )
    await db.execute(events.insert().values(**completed))
    await db.execute(runs.update().values(last_completed_at=NOW))
    assert await db.scalar(select(runs.c.run_at)) == NOW
    start = (NOW - timedelta(seconds=2)).astimezone(timezone(timedelta(hours=7)))
    started = event(keys, event_id="start", write_sequence=3, occurred_at=start)
    await db.execute(events.insert().values(**started))
    await db.execute(runs.update().values(first_started_at=start))
    late = {
        **first,
        "event_id": "later",
        "write_sequence": 4,
        "received_at": NOW + timedelta(days=1),
    }
    await db.execute(events.insert().values(**late))
    assert await db.scalar(select(runs.c.run_at)) == start.astimezone(UTC)
    rows = (await db.execute(select(events).order_by(events.c.write_sequence))).all()
    assert [row.event_id for row in rows] == ["e", "done", "start", "later"]
    assert rows[0].payload == rows[-1].payload == label
    assert rows[2].occurred_at == start and rows[3].received_at == late["received_at"]
    projected = (
        await db.execute(
            select(
                events.c.payload["evaluation"]["label"], events.c.payload["evaluation"]["score"]
            ).where(events.c.event_id == "later")
        )
    ).one()
    assert tuple(projected) == ("Đạt\x00~1", 0)


async def test_failed_transaction_cannot_leave_a_partial_run(db: AsyncConnection) -> None:
    with pytest.raises(IntegrityError, match="ck_events_write_sequence"):
        async with db.begin():
            keys = await add_run(db)
            await db.execute(events.insert().values(**event(keys)))
            await db.execute(
                events.insert().values(**event(keys, event_id="bad", write_sequence=0))
            )
    assert await db.scalar(text("SELECT count(*) FROM ingest.runs")) == 0
    assert await db.scalar(text("SELECT count(*) FROM ingest.events")) == 0
