"""Observable behavior shared by event storage adapters."""

import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

from reliability.ingest.domain import Event, Execution, ExecutionStatus, SourceContext
from reliability.ingest.ports import EventRepository, SaveResult, StoredEvent
from reliability.ingest.schemas import EventV1

pytestmark = pytest.mark.anyio
EXAMPLES = Path(__file__).resolve().parents[2] / "contracts/events/v1/examples"
RECEIVED = datetime(2026, 12, 30, 10, tzinfo=UTC)
LATER = RECEIVED + timedelta(minutes=1)


def example(name: str) -> Event:
    body = (EXAMPLES / f"{name}.json").read_bytes()
    return EventV1.model_validate_json(body).to_domain(SourceContext("support", "lab"))


async def test_replay_preserves_first_receipt_and_normalized_event(
    repository: EventRepository,
) -> None:
    event = example("rag-completed")
    assert await repository.get_by_key(event.event_key) is None
    assert await repository.list_by_run(event.run_key) == ()

    local = timezone(timedelta(hours=7))
    replay = replace(event, occurred_at=event.occurred_at.astimezone(local))
    assert (
        await repository.save(event, received_at=RECEIVED.astimezone(local)) is SaveResult.CREATED
    )
    assert await repository.save(replay, received_at=LATER) is SaveResult.DUPLICATE

    stored = await repository.get_by_key(event.event_key)
    assert stored == StoredEvent(event, RECEIVED)
    assert stored.received_at.tzinfo is UTC
    assert await repository.list_by_run(event.run_key) == (stored,)


async def test_event_key_conflict_never_changes_the_original_or_indexes(
    repository: EventRepository,
) -> None:
    event = example("rag-completed")
    assert await repository.save(event, received_at=RECEIVED) is SaveResult.CREATED
    for changed in (
        replace(event, execution=Execution(ExecutionStatus.ERROR, 1250)),
        replace(event, release_id="another-release"),
        replace(event, task_id="another-task"),
        replace(event, workload_id="another-workload"),
        replace(event, run_id="another-run"),
    ):
        assert await repository.save(changed, received_at=LATER) is SaveResult.EVENT_CONFLICT
        if changed.run_key != event.run_key:
            assert await repository.list_by_run(changed.run_key) == ()

    original = StoredEvent(event, RECEIVED)
    assert await repository.get_by_key(event.event_key) == original
    assert await repository.list_by_run(event.run_key) == (original,)


async def test_late_evaluation_must_match_run_even_from_another_source(
    repository: EventRepository,
) -> None:
    event = example("rag-completed")
    label = replace(example("rag-evaluated"), context=SourceContext("support", "reviewer"))
    assert await repository.save(event, received_at=RECEIVED) is SaveResult.CREATED

    for invalid in (replace(label, task_id="other"), replace(label, release_id="other")):
        assert await repository.save(invalid, received_at=LATER) is SaveResult.RUN_CONFLICT
        assert await repository.get_by_key(label.event_key) is None
        assert await repository.list_by_run(event.run_key) == (StoredEvent(event, RECEIVED),)

    assert await repository.save(label, received_at=LATER) is SaveResult.CREATED
    assert await repository.list_by_run(event.run_key) == (
        StoredEvent(event, RECEIVED),
        StoredEvent(label, LATER),
    )


async def test_run_snapshot_keeps_write_order_and_distinct_event_ids(
    repository: EventRepository,
) -> None:
    completed, started = example("rag-completed"), example("rag-started")
    label = example("rag-evaluated")
    another_label = replace(label, event_id="second-evaluation")
    assert await repository.save(completed, received_at=LATER) is SaveResult.CREATED
    snapshot = await repository.list_by_run(completed.run_key)
    for event in (started, label, another_label):
        assert await repository.save(event, received_at=RECEIVED) is SaveResult.CREATED

    assert snapshot == (StoredEvent(completed, LATER),)
    assert await repository.list_by_run(completed.run_key) == (
        *snapshot,
        StoredEvent(started, RECEIVED),
        StoredEvent(label, RECEIVED),
        StoredEvent(another_label, RECEIVED),
    )


async def test_projects_workloads_and_retry_runs_are_independent(
    repository: EventRepository,
) -> None:
    rag = example("rag-completed")
    batch = example("batch-completed")
    other_project = replace(rag, context=SourceContext("sales", "lab"), task_id="other")
    retry = replace(rag, run_id="retry", event_id="retry-completed")

    events = (rag, batch, other_project, retry)
    for event in events:
        assert await repository.save(event, received_at=RECEIVED) is SaveResult.CREATED
    for event in events:
        stored = StoredEvent(event, RECEIVED)
        assert await repository.get_by_key(event.event_key) == stored
        assert await repository.list_by_run(event.run_key) == (stored,)


async def test_two_sources_can_reuse_an_event_id_in_one_run(repository: EventRepository) -> None:
    event = example("rag-started")
    other = replace(event, context=SourceContext("support", "observer"))
    assert await repository.save(event, received_at=RECEIVED) is SaveResult.CREATED
    assert await repository.save(other, received_at=LATER) is SaveResult.CREATED
    assert await repository.list_by_run(event.run_key) == (
        StoredEvent(event, RECEIVED),
        StoredEvent(other, LATER),
    )


async def test_concurrent_replays_create_exactly_one_record(repository: EventRepository) -> None:
    event = example("rag-completed")
    times = [RECEIVED + timedelta(seconds=i) for i in range(100)]
    results = await asyncio.gather(*(repository.save(event, received_at=t) for t in times))

    assert results.count(SaveResult.CREATED) == 1
    assert results.count(SaveResult.DUPLICATE) == 99
    winner = StoredEvent(event, times[results.index(SaveResult.CREATED)])
    assert await repository.get_by_key(event.event_key) == winner
    assert await repository.list_by_run(event.run_key) == (winner,)


@pytest.mark.parametrize("conflict", [SaveResult.EVENT_CONFLICT, SaveResult.RUN_CONFLICT])
async def test_concurrent_conflicts_keep_only_the_winning_write(
    repository: EventRepository, conflict: SaveResult
) -> None:
    label = example("rag-evaluated")
    event_id = label.event_id if conflict is SaveResult.EVENT_CONFLICT else "second"
    other = replace(label, event_id=event_id, task_id="other")
    results = await asyncio.gather(
        repository.save(label, received_at=RECEIVED),
        repository.save(other, received_at=LATER),
    )

    assert set(results) == {SaveResult.CREATED, conflict}
    writes = (StoredEvent(label, RECEIVED), StoredEvent(other, LATER))
    winner = writes[results.index(SaveResult.CREATED)]
    assert await repository.get_by_key(winner.event.event_key) == winner
    assert await repository.list_by_run(label.run_key) == (winner,)
    if conflict is SaveResult.RUN_CONFLICT:
        rejected = writes[results.index(conflict)]
        assert await repository.get_by_key(rejected.event.event_key) is None
