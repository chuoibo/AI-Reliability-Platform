"""Map v1 domain objects to SQLAlchemy values and back."""

from collections.abc import Mapping
from dataclasses import asdict
from datetime import datetime
from hashlib import sha256
from typing import Any

from reliability.ingest.domain import (
    Evaluation,
    EvaluationKind,
    EvaluationSource,
    EvaluationStatus,
    Event,
    EventKey,
    EventType,
    Execution,
    ExecutionStatus,
    RunKey,
    SourceContext,
)
from reliability.ingest.ports import RepositoryError, StoredEvent


def _digest(value: str) -> bytes:
    return sha256(value.encode("utf-8")).digest()


def event_params(key: EventKey) -> dict[str, bytes]:
    return {
        "p_project": _digest(key.project_id),
        "p_source": _digest(key.source_id),
        "p_event": _digest(key.event_id),
    }


def run_params(key: RunKey) -> dict[str, bytes]:
    return {
        "p_project": _digest(key.project_id),
        "p_workload": _digest(key.workload_id),
        "p_run": _digest(key.run_id),
    }


def run_values(event: Event) -> dict[str, object]:
    return {
        "project_id": event.context.project_id,
        "workload_id": event.workload_id,
        "run_id": event.run_id,
        "task_id": event.task_id,
        "release_id": event.release_id,
        "first_started_at": event.occurred_at
        if event.event_type is EventType.RUN_STARTED
        else None,
        "last_completed_at": event.occurred_at
        if event.event_type is EventType.RUN_COMPLETED
        else None,
    }


def event_values(record: StoredEvent) -> dict[str, object]:
    event = record.event
    payload = {}
    if event.execution:
        payload["execution"] = asdict(event.execution)
    if event.evaluation:
        payload["evaluation"] = {
            **asdict(event.evaluation),
            "evaluated_at": event.evaluation.evaluated_at.isoformat(),
        }
    return {
        "source_id": event.context.source_id,
        "event_id": event.event_id,
        "schema_version": event.schema_version,
        "event_type": event.event_type.value,
        "occurred_at": event.occurred_at,
        "received_at": record.received_at,
        "payload": payload,
    }


def stored_event(row: Mapping[Any, Any]) -> StoredEvent:
    """Revalidate persisted data without propagating payloads in exceptions."""
    try:
        payload = row["payload"]
        execution = None
        evaluation = None
        if "execution" in payload:
            fields = dict(payload["execution"])
            fields["status"] = ExecutionStatus(fields["status"])
            execution = Execution(**fields)
        if "evaluation" in payload:
            fields = dict(payload["evaluation"])
            fields["kind"] = EvaluationKind(fields["kind"])
            fields["source"] = EvaluationSource(fields["source"])
            fields["status"] = EvaluationStatus(fields["status"])
            fields["evaluated_at"] = datetime.fromisoformat(fields["evaluated_at"])
            evaluation = Evaluation(**fields)
        event = Event(
            context=SourceContext(row["project_id"], row["source_id"]),
            schema_version=row["schema_version"],
            event_id=row["event_id"],
            event_type=EventType(row["event_type"]),
            workload_id=row["workload_id"],
            release_id=row["release_id"],
            task_id=row["task_id"],
            run_id=row["run_id"],
            occurred_at=row["occurred_at"],
            execution=execution,
            evaluation=evaluation,
        )
        return StoredEvent(event, row["received_at"])
    except (KeyError, TypeError, ValueError, OverflowError):
        raise RepositoryError("Invalid stored event") from None
