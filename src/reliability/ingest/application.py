"""Ingest and query use cases, independent of HTTP and the storage adapter."""

from collections.abc import Callable
from datetime import UTC, datetime

from reliability.ingest.aggregation import RunSummary, aggregate_run
from reliability.ingest.domain import Event, RunKey, normalize_utc
from reliability.ingest.ports import EventRepository, SaveResult


def _utc_now() -> datetime:
    return datetime.now(UTC)


async def ingest_event(
    repository: EventRepository, event: Event, *, clock: Callable[[], datetime] = _utc_now
) -> SaveResult:
    """Record the receipt time and let the repository decide the write atomically."""
    return await repository.save(event, received_at=normalize_utc(clock()))


async def get_run(repository: EventRepository, key: RunKey) -> RunSummary | None:
    """Rebuild the current summary from one snapshot, including any late evidence."""
    return aggregate_run(await repository.list_by_run(key))
