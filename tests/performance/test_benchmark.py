"""Closed-loop benchmark on a migrated database with a fixed seed and pool size."""

import asyncio
import json
import random
import time
from collections import Counter
from dataclasses import replace
from datetime import timedelta

import pytest
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.exc import TimeoutError as PoolTimeout
from sqlalchemy.ext.asyncio import AsyncEngine

from reliability.config import DatabaseSettings
from reliability.database.engine import database_engine
from reliability.ingest.adapters.postgres import PostgresEventRepository
from reliability.ingest.domain import Event, EventType, Execution, ExecutionStatus
from reliability.ingest.ports import RepositoryError, RepositoryUnavailable, SaveResult, StoredEvent
from tests.performance.dataset import AT, EVENTS, RUNS, seed, started
from tests.performance.metrics import Sample, current, instrument, resources, summarize

pytestmark = [pytest.mark.performance, pytest.mark.anyio]

MIX = ["new"] * 8 + ["append"] * 5 + ["replay"] + ["get"] * 3 + ["list"] * 3
PROFILES = {
    "mixed": MIX,
    "burst": MIX,
    "recovery": MIX,
    "read": ["get", "list"],
    "write": ["new", "append"],
    "hot": ["hot"],
    "duplicate": ["duplicate"],
}


def workload(profile: str, size: int) -> list[tuple[str, Event]]:
    rng = random.Random(1102)
    kinds = PROFILES[profile] * (size // len(PROFILES[profile]))
    rng.shuffle(kinds)
    items = []
    for i, kind in enumerate(kinds):
        item = started(rng.randint(1, RUNS))
        if kind in {"new", "duplicate"}:
            number = i if kind == "new" else 0
            item = replace(started(number), event_id=f"n{number}", run_id=f"n{number}")
        if kind in {"append", "hot"}:
            item = replace(
                started(1) if kind == "hot" else item,
                event_type=EventType.RUN_COMPLETED,
                event_id=f"a{i}",
                occurred_at=AT + timedelta(minutes=1),
                execution=Execution(ExecutionStatus.SUCCESS, 60000),
            )
        items.append((kind, item))
    assert len(items) == size
    return items


async def operate(repo: PostgresEventRepository, kind: str, item: Event) -> str:
    if kind == "get":
        assert await repo.get_by_key(item.event_key) == StoredEvent(item, AT)
        return "read"
    if kind == "list":
        rows = await repo.list_by_run(item.run_key)
        assert len(rows) >= 5 and rows[0] == StoredEvent(item, AT)
        assert all(row.event.run_key == item.run_key for row in rows)
        return "read"
    return (await repo.save(item, received_at=AT)).value


async def verify_and_restore(engine: AsyncEngine, created: int, new_runs: int) -> None:
    async with engine.begin() as conn:
        assert await conn.scalar(text("SELECT count(*) FROM ingest.events")) == EVENTS + created
        assert await conn.scalar(text("SELECT count(*) FROM ingest.runs")) == RUNS + new_runs
        # Sequence uniqueness and a positive lower bound are enforced by the schema.
        assert not await conn.scalar(
            text("""
            SELECT EXISTS (
                SELECT 1 FROM ingest.runs LEFT JOIN ingest.events
                USING (project_key, workload_key, run_key)
                GROUP BY project_key, workload_key, run_key
                HAVING count(write_sequence) = 0 OR count(write_sequence) <> max(write_sequence)
            )
        """)
        )
        # Only benchmark writes have the prefixes n (new) or a (append).
        deleted = await conn.exec_driver_sql(
            "DELETE FROM ingest.events WHERE get_byte(event_id, 0) IN (97, 110)"
        )
        assert deleted.rowcount == created
        deleted = await conn.exec_driver_sql(
            "DELETE FROM ingest.runs WHERE get_byte(run_id, 0) = 110"
        )
        assert deleted.rowcount == new_runs


async def trial(
    engine: AsyncEngine, container: str, profile: str, clients: int, size: int, repeat: int
) -> None:
    repo = PostgresEventRepository(engine)
    items = workload(profile, size)
    work = iter(items)
    counts: Counter[str] = Counter()
    samples: list[Sample] = []

    async def worker() -> None:
        for kind, item in work:
            sample = Sample(kind)
            token = current.set(sample)
            try:
                counts[await operate(repo, kind, item)] += 1
            except RepositoryUnavailable as exc:
                source = exc.__context__
                state = getattr(getattr(source, "orig", source), "sqlstate", None)
                timeout = isinstance(source, (TimeoutError, PoolTimeout)) or state in {
                    "55P03",
                    "57014",
                }
                counts["timeout" if timeout else "unavailable"] += 1
            except RepositoryError:
                counts["error"] += 1
            finally:
                sample.elapsed = time.perf_counter() - sample.start
                current.reset(token)
                samples.append(sample)

    before = resources(container)
    start = time.perf_counter()
    await asyncio.gather(*(worker() for _ in range(clients)))
    seconds = time.perf_counter() - start
    after = resources(container)
    kinds = Counter(kind for kind, _ in items)
    if repeat:
        print(
            json.dumps(
                {
                    "profile": profile,
                    "clients": clients,
                    "repeat": repeat,
                    "ops_s": round(size / seconds, 1),
                    "counts": counts,
                    **summarize(samples),
                    "ops": {k: summarize([s for s in samples if s.kind == k]) for k in kinds},
                    **{
                        (k.removesuffix("_s") + "_pct" if k.endswith("_s") else k): round(
                            (v - before[k]) / seconds * 100 if k.endswith("_s") else v, 2
                        )
                        for k, v in after.items()
                    },
                }
            ),
            flush=True,
        )
    expected = Counter(
        created=kinds["new"] + kinds["append"] + kinds["hot"] + int(profile == "duplicate"),
        duplicate=kinds["replay"] + max(0, kinds["duplicate"] - 1),
        read=kinds["get"] + kinds["list"],
    )
    assert counts == expected
    await verify_and_restore(
        engine, counts[SaveResult.CREATED], kinds["new"] + int(profile == "duplicate")
    )


async def test_benchmark(
    migrated_database: DatabaseSettings, postgres_container: tuple[str, SecretStr]
) -> None:
    container, _ = postgres_container
    config = migrated_database.model_copy(
        update={
            "db_pool_size": 5,
            "db_max_overflow": 5,
            "db_pool_timeout": 10,
        }
    )
    async with database_engine(config) as setup:
        await seed(setup)
        async with setup.connect() as conn:
            print("PostgreSQL", await conn.scalar(text("SHOW server_version")), flush=True)
    async with database_engine(config, for_ingest=True) as engine:
        instrument(engine)
        for profile, levels in [
            ("mixed", [1, 10, 50, 100]),
            ("read", [100]),
            ("write", [100]),
            ("duplicate", [100]),
            ("hot", [100]),
            ("burst", [100]),
            ("recovery", [10]),
        ]:
            for clients in levels:
                await trial(engine, container, profile, clients, 500, 0)
                for repeat in range(1, 4):
                    await trial(engine, container, profile, clients, 5000, repeat)
