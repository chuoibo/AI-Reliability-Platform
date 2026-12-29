"""Local benchmark instrumentation. Do not record SQL or parameters."""

import math
import time
from contextvars import ContextVar
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncEngine


@dataclass
class Sample:
    kind: str
    start: float = field(default_factory=time.perf_counter)
    elapsed: float = 0
    checkout: float = 0
    query_start: float = 0
    sql: float = 0
    statements: int = 0


current: ContextVar[Sample | None] = ContextVar("current", default=None)


def instrument(engine: AsyncEngine) -> None:
    @event.listens_for(engine.sync_engine, "checkout")
    def checkout(*_: object) -> None:
        if (sample := current.get()) and not sample.checkout:
            sample.checkout = time.perf_counter() - sample.start

    @event.listens_for(engine.sync_engine, "before_cursor_execute")
    def before(*_: object) -> None:
        if sample := current.get():
            sample.statements += 1
            sample.query_start = time.perf_counter()

    @event.listens_for(engine.sync_engine, "after_cursor_execute")
    def after(*_: object) -> None:
        if sample := current.get():
            sample.sql += time.perf_counter() - sample.query_start


def quantiles(values: list[float]) -> list[float]:
    values.sort()
    return [round(1000 * values[math.ceil(len(values) * p / 100) - 1], 3) for p in (50, 95, 99)]


def summarize(samples: list[Sample]) -> dict[str, object]:
    return {
        "n": len(samples),
        "ms": quantiles([s.elapsed for s in samples]),
        "checkout_ms": quantiles([s.checkout for s in samples]),
        "sql_ms": quantiles([s.sql for s in samples]),
        "sql_count": sum(s.statements for s in samples),
    }


def resources(container: str) -> dict[str, float]:
    # Docker on local Linux with cgroup v2. Leave metrics absent on remote daemons.
    stats = {"client_cpu_s": time.process_time()}
    folder = Path("/sys/fs/cgroup/system.slice") / f"docker-{container}.scope"
    try:
        cpu = (folder / "cpu.stat").read_text().splitlines()
        stats["pg_cpu_s"] = int(dict(line.split() for line in cpu)["usage_usec"]) / 1e6
        stats["pg_mib"] = int((folder / "memory.current").read_text()) / 2**20
    except OSError:
        pass
    return stats
