import asyncio
from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime

import pytest

from reliability.ingest.adapters.memory import InMemoryEventRepository
from reliability.ingest.domain import Event, EventType, SourceContext
from reliability.ingest.ports import SaveResult, StoredEvent

pytestmark = pytest.mark.anyio
RECEIVED = datetime(2026, 12, 29, 10, tzinfo=UTC)


@pytest.fixture
def event() -> Event:
    return Event(
        context=SourceContext("support", "lab"),
        schema_version=1,
        event_id="evt-1",
        event_type=EventType.RUN_STARTED,
        workload_id="rag",
        release_id="v1",
        task_id="task-1",
        run_id="run-1",
        occurred_at=RECEIVED,
    )


@pytest.mark.parametrize("limit", [0, -1, True, False, 1.5, "1"])
def test_capacity_requires_a_positive_integer(limit: int) -> None:
    with pytest.raises(ValueError, match="max_events"):
        InMemoryEventRepository(max_events=limit)


def test_stored_event_is_immutable(event: Event) -> None:
    stored = StoredEvent(event, RECEIVED)
    for name, value in (("event", event), ("received_at", RECEIVED)):
        with pytest.raises(FrozenInstanceError):
            setattr(stored, name, value)


async def test_another_instance_starts_empty(event: Event) -> None:
    first = InMemoryEventRepository()
    second = InMemoryEventRepository()
    assert await first.save(event, received_at=RECEIVED) is SaveResult.CREATED
    assert await second.get_by_key(event.event_key) is None
    assert await second.list_by_run(event.run_key) == ()


async def test_invalid_receipt_does_not_reserve_key_or_capacity(event: Event) -> None:
    repository = InMemoryEventRepository(max_events=1)
    with pytest.raises(ValueError, match="timezone"):
        await repository.save(event, received_at=RECEIVED.replace(tzinfo=None))
    assert await repository.get_by_key(event.event_key) is None
    assert await repository.list_by_run(event.run_key) == ()
    assert await repository.save(event, received_at=RECEIVED) is SaveResult.CREATED


async def test_full_repository_still_recognizes_replays_and_conflicts(event: Event) -> None:
    repository = InMemoryEventRepository(max_events=1)
    assert await repository.save(event, received_at=RECEIVED) is SaveResult.CREATED
    assert await repository.save(event, received_at=RECEIVED) is SaveResult.DUPLICATE

    changed = replace(event, release_id="v2")
    assert await repository.save(changed, received_at=RECEIVED) is SaveResult.EVENT_CONFLICT
    inconsistent = replace(changed, event_id="evt-2")
    assert await repository.save(inconsistent, received_at=RECEIVED) is SaveResult.RUN_CONFLICT
    new = replace(event, event_id="evt-2")
    assert await repository.save(new, received_at=RECEIVED) is SaveResult.CAPACITY_EXCEEDED
    assert await repository.get_by_key(new.event_key) is None
    assert await repository.get_by_key(event.event_key) == StoredEvent(event, RECEIVED)
    assert await repository.list_by_run(event.run_key) == (StoredEvent(event, RECEIVED),)


async def test_only_one_concurrent_write_can_take_the_last_slot(event: Event) -> None:
    repository = InMemoryEventRepository(max_events=2)
    assert await repository.save(event, received_at=RECEIVED) is SaveResult.CREATED
    assert await repository.save(event, received_at=RECEIVED) is SaveResult.DUPLICATE
    candidates = [replace(event, event_id=f"evt-{i}", run_id=f"run-{i}") for i in (2, 3)]
    results = await asyncio.gather(
        *(repository.save(candidate, received_at=RECEIVED) for candidate in candidates)
    )

    assert set(results) == {SaveResult.CREATED, SaveResult.CAPACITY_EXCEEDED}
    winner = candidates[results.index(SaveResult.CREATED)]
    rejected = candidates[results.index(SaveResult.CAPACITY_EXCEEDED)]
    assert await repository.list_by_run(winner.run_key) == (StoredEvent(winner, RECEIVED),)
    assert await repository.get_by_key(rejected.event_key) is None
    assert await repository.list_by_run(rejected.run_key) == ()
    assert await repository.list_by_run(event.run_key) == (StoredEvent(event, RECEIVED),)
