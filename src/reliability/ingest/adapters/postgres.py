"""Append-only event storage at PostgreSQL READ COMMITTED isolation."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime

from sqlalchemy.engine import RowMapping
from sqlalchemy.exc import DBAPIError, SQLAlchemyError
from sqlalchemy.exc import TimeoutError as PoolTimeout
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from reliability.ingest.adapters import queries
from reliability.ingest.adapters.mappers import (
    event_params,
    event_values,
    run_params,
    run_values,
    stored_event,
)
from reliability.ingest.domain import Event, EventKey, EventType, RunKey
from reliability.ingest.ports import RepositoryError, RepositoryUnavailable, SaveResult, StoredEvent


class _LostInsert(Exception):
    """Roll back the provisional run before reading the winner."""


class _DiskFull(RepositoryError):
    pass


@contextmanager
def _storage_errors() -> Iterator[None]:
    try:
        yield
    except (OSError, PoolTimeout):
        raise RepositoryUnavailable("Database unavailable") from None
    except (SQLAlchemyError, ValueError, OverflowError) as exc:
        original = exc.orig if isinstance(exc, DBAPIError) else exc
        state = getattr(original, "sqlstate", None) or ""
        if state == "53100":
            raise _DiskFull("Database full") from None
        if (
            state.startswith("08")
            or state in {"40001", "40P01", "55P03", "57014", "53300", "57P01", "57P02", "57P03"}
            or (isinstance(exc, DBAPIError) and exc.connection_invalidated)
        ):
            raise RepositoryUnavailable("Database unavailable") from None
        raise RepositoryError("Database operation failed") from None


async def _find(connection: AsyncConnection, key: EventKey) -> StoredEvent | None:
    result = await connection.execute(queries.GET_EVENT, event_params(key))
    row = result.mappings().one_or_none()
    if row is None:
        return None
    record = stored_event(row)
    if record.event.event_key != key:
        raise RepositoryError("Inconsistent event key")
    return record


def _classify(existing: StoredEvent, event: Event) -> SaveResult:
    return SaveResult.DUPLICATE if existing.event == event else SaveResult.EVENT_CONFLICT


async def _update_times(
    connection: AsyncConnection, row: RowMapping, event: Event, params: dict[str, bytes]
) -> None:
    at = event.occurred_at
    if event.event_type is EventType.RUN_STARTED:
        if row.first_started_at is None or at < row.first_started_at:
            await connection.execute(queries.SET_START, {**params, "at": at})
    elif event.event_type is EventType.RUN_COMPLETED:
        if row.last_completed_at is None or at > row.last_completed_at:
            await connection.execute(queries.SET_END, {**params, "at": at})


async def _write(connection: AsyncConnection, record: StoredEvent) -> SaveResult:
    event = record.event
    existing = await _find(connection, event.event_key)
    if existing is not None:
        return _classify(existing, event)

    key = event.run_key
    params = run_params(key)
    values = event_values(record)
    result = await connection.execute(queries.START_HISTORY, {**run_values(event), **values})
    created = result.one_or_none()
    if created is not None:
        if created[:3] != (params["p_project"], params["p_workload"], params["p_run"]):
            raise RepositoryError("Inconsistent run key")
        if created[3] is None:
            raise _LostInsert
        return SaveResult.CREATED

    result = await connection.execute(queries.LOCK_RUN, params)
    row = result.mappings().one()
    if (row.project_id, row.workload_id, row.run_id) != (
        key.project_id,
        key.workload_id,
        key.run_id,
    ):
        raise RepositoryError("Inconsistent run key")
    if row.task_id != event.task_id or row.release_id != event.release_id:
        # The lock may have waited for a concurrent insert of the same event.
        existing = await _find(connection, event.event_key)
        return _classify(existing, event) if existing else SaveResult.RUN_CONFLICT

    # A separate statement after FOR UPDATE sees the previous writer's sequence.
    sequence = await connection.scalar(queries.APPEND_EVENT, {**params, **values})
    if sequence is None:
        raise _LostInsert
    await _update_times(connection, row, event, params)
    return SaveResult.CREATED


class PostgresEventRepository:
    """Share one pool across requests. The caller owns the engine."""

    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def save(self, event: Event, *, received_at: datetime) -> SaveResult:
        record = StoredEvent(event, received_at)
        try:
            with _storage_errors():
                async with self._engine.begin() as connection:
                    return await _write(connection, record)
        except _LostInsert:
            winner = await self.get_by_key(event.event_key)
            if winner is None:
                raise RepositoryError("Missing winning event") from None
            return _classify(winner, event)
        except _DiskFull:
            return SaveResult.CAPACITY_EXCEEDED

    async def get_by_key(self, key: EventKey) -> StoredEvent | None:
        with _storage_errors():
            async with self._engine.connect() as connection:
                return await _find(connection, key)

    async def list_by_run(self, key: RunKey) -> tuple[StoredEvent, ...]:
        with _storage_errors():
            async with self._engine.connect() as connection:
                result = await connection.execute(queries.LIST_EVENTS, run_params(key))
                records = tuple(stored_event(row) for row in result.mappings())
                if records and records[0].event.run_key != key:
                    raise RepositoryError("Inconsistent run key")
                return records
