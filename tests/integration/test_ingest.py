"""Event Contract v1 through the ingest use cases and the local repository."""

from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from reliability.ingest.adapters.memory import InMemoryEventRepository
from reliability.ingest.application import get_run, ingest_event
from reliability.ingest.domain import EvaluationStatus, Event, SourceContext
from reliability.ingest.ports import SaveResult, StoredEvent
from reliability.ingest.schemas import EventV1

pytestmark = pytest.mark.anyio
EXAMPLES = Path(__file__).resolve().parents[2] / "contracts/events/v1/examples"


def example(name: str) -> Event:
    body = (EXAMPLES / f"{name}.json").read_bytes()
    return EventV1.model_validate_json(body).to_domain(SourceContext("support", "lab"))


async def test_rag_and_batch_receive_late_evidence_independently() -> None:
    repo = InMemoryEventRepository()
    rag, batch = example("rag-completed"), example("batch-completed")
    assert rag.run_id == batch.run_id
    assert await get_run(repo, rag.run_key) is None
    for event in (rag, batch):
        assert await ingest_event(repo, event) is SaveResult.CREATED

    initial = await get_run(repo, batch.run_key)
    assert initial is not None
    assert initial.execution.status == "success"
    assert initial.execution.duration_ms == 8
    assert initial.ai_quality.status == initial.business_outcome.status == "pending"

    start, quality = example("rag-started"), example("rag-evaluated")
    for event in (quality, start):
        assert await ingest_event(repo, event) is SaveResult.CREATED
    result = await get_run(repo, rag.run_key)
    assert result is not None
    assert result.release_id == rag.release_id
    assert result.execution.started_at == start.occurred_at
    assert result.execution.completed_at == rag.occurred_at
    assert result.execution.status == "success"
    assert result.execution.duration_ms == 1250
    assert result.business_outcome.status == "pending"
    (groundedness,) = result.ai_quality.metrics
    assert groundedness.metric_name == "groundedness"
    assert groundedness.status is EvaluationStatus.KNOWN
    assert (groundedness.label, groundedness.score, groundedness.unit) == ("fail", 0.25, "ratio")
    assert tuple(record.event for record in result.events) == (rag, quality, start)
    assert await get_run(repo, batch.run_key) == initial

    outcome = example("batch-evaluated")
    assert await ingest_event(repo, outcome) is SaveResult.CREATED
    updated = await get_run(repo, batch.run_key)
    assert updated is not None
    assert updated.release_id == batch.release_id
    assert updated.execution == initial.execution
    assert updated.ai_quality.status == "pending"
    (routing,) = updated.business_outcome.metrics
    assert routing.label == "pass" and routing.score is None
    assert initial.business_outcome.status == "pending"
    assert await get_run(repo, rag.run_key) == result


async def test_ingest_preserves_the_first_receipt_and_returns_all_repository_outcomes() -> None:
    repo = InMemoryEventRepository(max_events=1)
    event = example("rag-completed")
    receipt = datetime.fromisoformat("2026-12-30T17:00:00+07:00")
    assert await ingest_event(repo, event, clock=lambda: receipt) is SaveResult.CREATED
    assert await ingest_event(repo, event) is SaveResult.DUPLICATE
    changed = replace(event, task_id="other")
    assert await ingest_event(repo, changed) is SaveResult.EVENT_CONFLICT
    inconsistent = replace(changed, event_id="other")
    assert await ingest_event(repo, inconsistent) is SaveResult.RUN_CONFLICT
    assert await ingest_event(repo, example("rag-started")) is SaveResult.CAPACITY_EXCEEDED

    summary = await get_run(repo, event.run_key)
    assert summary is not None
    assert summary.events == (StoredEvent(event, receipt),)
    assert summary.events[0].received_at.tzinfo is UTC
    assert summary.execution.completed_at == event.occurred_at


async def test_retry_and_project_boundaries_keep_separate_runs() -> None:
    repo = InMemoryEventRepository()
    event = example("rag-completed")
    retry = replace(event, run_id="retry-1", event_id="retry-completed")
    other = replace(event, context=SourceContext("sales", "lab"), task_id="other")
    assert await ingest_event(repo, event) is SaveResult.CREATED
    assert await get_run(repo, other.run_key) is None
    assert await ingest_event(repo, retry) is SaveResult.CREATED
    assert await ingest_event(repo, other) is SaveResult.CREATED

    for expected in (event, retry, other):
        summary = await get_run(repo, expected.run_key)
        assert summary is not None
        assert summary.task_id == expected.task_id
        assert summary.project_id == expected.context.project_id
        assert summary.run_id == expected.run_id
        assert tuple(record.event for record in summary.events) == (expected,)
