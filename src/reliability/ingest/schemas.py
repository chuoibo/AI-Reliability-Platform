"""Version 1 event input contract and HTTP response models."""

import json
import re
from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    RootModel,
)

from .aggregation import EvaluationGroup, ExecutionSummary, MetricSummary, RunSummary
from .domain import (
    Evaluation,
    EvaluationKind,
    EvaluationSource,
    EvaluationStatus,
    Event,
    EventType,
    Execution,
    ExecutionStatus,
    SourceContext,
    normalize_utc,
)
from .ports import SaveResult, StoredEvent

# Reject finer precision instead of silently collapsing distinct instants in datetime.
_TIMESTAMP = (
    r"^[0-9]{4}-[0-9]{2}-[0-9]{2}[Tt][0-9]{2}:[0-9]{2}:[0-9]{2}"
    r"(\.[0-9]{1,6})?([Zz]|[+-][0-9]{2}:[0-9]{2})$"
)


def _timestamp_text(value: object) -> str:
    # AwareDatetime also accepts Unix timestamps, including numeric strings.
    if not isinstance(value, str) or not re.fullmatch(_TIMESTAMP, value):
        raise ValueError("Expected an RFC 3339 timestamp with at most six fractional digits")
    return value


NonBlank = Annotated[str, Field(pattern=r"\S")]
Timestamp = Annotated[
    AwareDatetime,
    BeforeValidator(_timestamp_text),
    AfterValidator(normalize_utc),
    Field(json_schema_extra={"pattern": _TIMESTAMP}),
]


class _Input(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ExecutionV1(_Input):
    status: ExecutionStatus
    duration_ms: Annotated[int, Field(strict=True, ge=0)]


class _Assessment(_Input):
    kind: EvaluationKind
    metric_name: NonBlank
    evaluator_version: NonBlank
    source: EvaluationSource
    evaluated_at: Timestamp


class _Known(_Assessment):
    status: Literal[EvaluationStatus.KNOWN]
    reason: NonBlank | None = None


class ScoredEvaluation(_Known):
    score: Annotated[float, Field(strict=True, allow_inf_nan=False)]
    unit: NonBlank
    label: NonBlank | None = None


class LabelledEvaluation(_Known):
    label: NonBlank


class UnknownEvaluation(_Assessment):
    status: Literal[EvaluationStatus.UNKNOWN]
    reason: NonBlank


class InapplicableEvaluation(_Assessment):
    status: Literal[EvaluationStatus.NOT_APPLICABLE]
    reason: NonBlank | None = None


class _Envelope(_Input):
    schema_version: Annotated[int, Field(strict=True, ge=1, le=1)]
    event_id: NonBlank
    workload_id: NonBlank
    release_id: NonBlank
    task_id: NonBlank
    run_id: NonBlank
    occurred_at: Timestamp


class RunStarted(_Envelope):
    event_type: Literal[EventType.RUN_STARTED]


class RunCompleted(_Envelope):
    event_type: Literal[EventType.RUN_COMPLETED]
    execution: ExecutionV1


class EvaluationRecorded(_Envelope):
    event_type: Literal[EventType.EVALUATION_RECORDED]
    # Separate shapes keep score/unit and reason requirements in the exported schema.
    evaluation: ScoredEvaluation | LabelledEvaluation | UnknownEvaluation | InapplicableEvaluation


EventBody = Annotated[
    RunStarted | RunCompleted | EvaluationRecorded,
    Field(discriminator="event_type"),
]


class EventV1(RootModel[EventBody]):
    """One event supplied by a workload, without receiver-owned metadata."""

    model_config = ConfigDict(
        frozen=True, json_schema_extra={"$schema": "https://json-schema.org/draft/2020-12/schema"}
    )

    def to_domain(self, context: SourceContext) -> Event:
        body = self.root
        execution = None
        evaluation = None
        if isinstance(body, RunCompleted):
            execution = Execution(body.execution.status, body.execution.duration_ms)
        elif isinstance(body, EvaluationRecorded):
            evaluation = Evaluation(**body.evaluation.model_dump())
        return Event(
            context=context,
            schema_version=body.schema_version,
            event_id=body.event_id,
            event_type=body.event_type,
            workload_id=body.workload_id,
            release_id=body.release_id,
            task_id=body.task_id,
            run_id=body.run_id,
            occurred_at=body.occurred_at,
            execution=execution,
            evaluation=evaluation,
        )


class EventReceipt(BaseModel):
    result: Literal[SaveResult.CREATED, SaveResult.DUPLICATE]
    event_id: str
    workload_id: str
    run_id: str


class EventEvidence(BaseModel):
    """Validated event fields with the original source and receipt timestamp."""

    schema_version: int
    source_id: str
    event_id: str
    event_type: EventType
    workload_id: str
    release_id: str
    task_id: str
    run_id: str
    occurred_at: datetime
    received_at: datetime
    execution: Execution | None
    evaluation: Evaluation | None

    @classmethod
    def from_record(cls, record: StoredEvent) -> "EventEvidence":
        event = record.event
        return cls(
            schema_version=event.schema_version,
            source_id=event.context.source_id,
            event_id=event.event_id,
            event_type=event.event_type,
            workload_id=event.workload_id,
            release_id=event.release_id,
            task_id=event.task_id,
            run_id=event.run_id,
            occurred_at=event.occurred_at,
            received_at=record.received_at,
            execution=event.execution,
            evaluation=event.evaluation,
        )


class EvaluationGroupResponse(BaseModel):
    status: Literal["pending", "recorded"]
    metrics: tuple[MetricSummary, ...]

    @classmethod
    def from_group(cls, group: EvaluationGroup) -> "EvaluationGroupResponse":
        return cls(status=group.status, metrics=group.metrics)


class RunResponse(BaseModel):
    project_id: str
    workload_id: str
    run_id: str
    task_id: str
    release_id: str
    execution: ExecutionSummary
    ai_quality: EvaluationGroupResponse
    business_outcome: EvaluationGroupResponse
    events: tuple[EventEvidence, ...]

    @classmethod
    def from_summary(cls, summary: RunSummary) -> "RunResponse":
        return cls(
            project_id=summary.project_id,
            workload_id=summary.workload_id,
            run_id=summary.run_id,
            task_id=summary.task_id,
            release_id=summary.release_id,
            execution=summary.execution,
            ai_quality=EvaluationGroupResponse.from_group(summary.ai_quality),
            business_outcome=EvaluationGroupResponse.from_group(summary.business_outcome),
            events=tuple(EventEvidence.from_record(record) for record in summary.events),
        )


if __name__ == "__main__":
    print(json.dumps(EventV1.model_json_schema(), indent=2, sort_keys=True))
