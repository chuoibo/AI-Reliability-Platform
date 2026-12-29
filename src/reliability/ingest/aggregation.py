"""Derive a run from its stored evidence without changing the event history."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from reliability.ingest.domain import (
    Evaluation,
    EvaluationKind,
    EvaluationStatus,
    EventType,
    ExecutionStatus,
)
from reliability.ingest.ports import StoredEvent


@dataclass(frozen=True, slots=True)
class ExecutionSummary:
    status: ExecutionStatus | Literal["running", "unknown"]
    started_at: datetime | None
    completed_at: datetime | None = None
    duration_ms: int | None = None


@dataclass(frozen=True, slots=True)
class MetricSummary:
    metric_name: str
    evaluator_version: str
    status: EvaluationStatus
    score: float | None = None
    unit: str | None = None
    label: str | None = None
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class EvaluationGroup:
    metrics: tuple[MetricSummary, ...]

    @property
    def status(self) -> Literal["pending", "recorded"]:
        """Report whether evidence exists, independently of the individual results."""
        return "recorded" if self.metrics else "pending"


@dataclass(frozen=True, slots=True)
class RunSummary:
    project_id: str
    workload_id: str
    run_id: str
    task_id: str
    release_id: str
    execution: ExecutionSummary
    ai_quality: EvaluationGroup
    business_outcome: EvaluationGroup
    events: tuple[StoredEvent, ...]


def _execution(events: tuple[StoredEvent, ...]) -> ExecutionSummary:
    starts = (r.event.occurred_at for r in events if r.event.event_type is EventType.RUN_STARTED)
    started_at = min(starts, default=None)
    results = {r.event.execution for r in events if r.event.execution is not None}
    if not results:
        return ExecutionSummary("running" if started_at is not None else "unknown", started_at)
    if len(results) > 1:
        return ExecutionSummary("unknown", started_at)

    (result,) = results
    completed_at = max(r.event.occurred_at for r in events if r.event.execution is not None)
    return ExecutionSummary(result.status, started_at, completed_at, result.duration_ms)


def _metric(name: str, version: str, values: list[Evaluation]) -> MetricSummary:
    """Compare reported values without assigning priority to any source or arrival time."""
    statuses = {v.status for v in values}
    labels = {v.label for v in values if v.label is not None}
    scores = {(v.score, v.unit) for v in values if v.score is not None}
    if len(statuses) > 1 or len(labels) > 1 or len(scores) > 1:
        return MetricSummary(
            name, version, EvaluationStatus.UNKNOWN, reason="Conflicting evaluations"
        )

    reasons = {v.reason for v in values if v.reason is not None}
    reason = next(iter(reasons), None) if len(reasons) <= 1 else "Multiple reasons in event history"
    score, unit = next(iter(scores), (None, None))
    return MetricSummary(
        metric_name=name,
        evaluator_version=version,
        status=values[0].status,
        score=score,
        unit=unit,
        label=next(iter(labels), None),
        reason=reason,
    )


def _evaluations(events: tuple[StoredEvent, ...], kind: EvaluationKind) -> EvaluationGroup:
    groups: dict[tuple[str, str], list[Evaluation]] = defaultdict(list)
    for record in events:
        value = record.event.evaluation
        if value is not None and value.kind is kind:
            groups[value.metric_name, value.evaluator_version].append(value)
    return EvaluationGroup(
        tuple(_metric(name, version, values) for (name, version), values in sorted(groups.items()))
    )


def aggregate_run(events: tuple[StoredEvent, ...]) -> RunSummary | None:
    """Summarize one repository snapshot, preserving its original receipt order."""
    if not events:
        return None

    first = events[0].event
    key = first.run_key
    for record in events:
        event = record.event
        if (
            event.run_key != key
            or event.task_id != first.task_id
            or event.release_id != first.release_id
        ):
            raise ValueError("Expected events for a single run, task and release")

    return RunSummary(
        project_id=key.project_id,
        workload_id=key.workload_id,
        run_id=key.run_id,
        task_id=first.task_id,
        release_id=first.release_id,
        execution=_execution(events),
        ai_quality=_evaluations(events, EvaluationKind.AI_QUALITY),
        business_outcome=_evaluations(events, EvaluationKind.BUSINESS_OUTCOME),
        events=events,
    )
