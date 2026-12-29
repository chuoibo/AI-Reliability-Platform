"""In-memory storage for local development and tests."""

import asyncio
from datetime import datetime

from reliability.ingest.domain import Event, EventKey, RunKey
from reliability.ingest.ports import SaveResult, StoredEvent


class InMemoryEventRepository:
    """Keep events for the lifetime of one instance on a single asyncio loop."""

    def __init__(self, max_events: int | None = None) -> None:
        if max_events is not None and (type(max_events) is not int or max_events <= 0):
            raise ValueError("max_events must be a positive integer or None")
        self._max_events = max_events
        self._events: dict[EventKey, StoredEvent] = {}
        self._runs: dict[RunKey, list[EventKey]] = {}
        self._lock = asyncio.Lock()

    async def save(self, event: Event, *, received_at: datetime) -> SaveResult:
        record = StoredEvent(event, received_at)
        event_key = event.event_key
        run_key = event.run_key
        async with self._lock:
            existing = self._events.get(event_key)
            if existing is not None:
                if existing.event == event:
                    return SaveResult.DUPLICATE
                return SaveResult.EVENT_CONFLICT

            keys = self._runs.get(run_key)
            if keys:
                # The first accepted event establishes the run, even if it is an evaluation.
                first = self._events[keys[0]].event
                if first.task_id != event.task_id or first.release_id != event.release_id:
                    return SaveResult.RUN_CONFLICT

            if self._max_events is not None and len(self._events) >= self._max_events:
                return SaveResult.CAPACITY_EXCEEDED

            self._events[event_key] = record
            self._runs.setdefault(run_key, []).append(event_key)
            return SaveResult.CREATED

    async def get_by_key(self, key: EventKey) -> StoredEvent | None:
        async with self._lock:
            return self._events.get(key)

    async def list_by_run(self, key: RunKey) -> tuple[StoredEvent, ...]:
        async with self._lock:
            return tuple(self._events[event_key] for event_key in self._runs.get(key, ()))
