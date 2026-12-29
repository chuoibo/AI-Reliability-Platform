"""Identifiers and invariants for one event, independent of transport and storage."""

from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from math import isfinite


class EventType(StrEnum):
    RUN_STARTED = "run.started"
    RUN_COMPLETED = "run.completed"
    EVALUATION_RECORDED = "evaluation.recorded"


class ExecutionStatus(StrEnum):
    SUCCESS = "success"
    ERROR = "error"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"


class EvaluationKind(StrEnum):
    AI_QUALITY = "ai_quality"
    BUSINESS_OUTCOME = "business_outcome"


class EvaluationSource(StrEnum):
    GROUND_TRUTH = "ground_truth"
    RULE = "rule"
    EXTERNAL = "external"
    HUMAN = "human"
    MODEL = "model"


class EvaluationStatus(StrEnum):
    KNOWN = "known"
    UNKNOWN = "unknown"
    NOT_APPLICABLE = "not_applicable"


def _require_text(**fields: str) -> None:
    for name, value in fields.items():
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{name} must be a non-blank string")


def normalize_utc(value: datetime) -> datetime:
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("A timestamp must have a timezone")
    try:
        return value.astimezone(UTC)
    except OverflowError as exc:
        raise ValueError("Timestamp outside the supported UTC range") from exc


@dataclass(frozen=True, slots=True)
class SourceContext:
    """Identity supplied by the receiver, separate from the event body."""

    project_id: str
    source_id: str

    def __post_init__(self) -> None:
        _require_text(project_id=self.project_id, source_id=self.source_id)


@dataclass(frozen=True, slots=True)
class EventKey:
    project_id: str
    source_id: str
    event_id: str

    def __post_init__(self) -> None:
        _require_text(project_id=self.project_id, source_id=self.source_id, event_id=self.event_id)


@dataclass(frozen=True, slots=True)
class RunKey:
    project_id: str
    workload_id: str
    run_id: str

    def __post_init__(self) -> None:
        _require_text(project_id=self.project_id, workload_id=self.workload_id, run_id=self.run_id)


@dataclass(frozen=True, slots=True)
class Execution:
    status: ExecutionStatus
    duration_ms: int

    def __post_init__(self) -> None:
        if not isinstance(self.status, ExecutionStatus):
            raise ValueError("Invalid execution status")
        if type(self.duration_ms) is not int or self.duration_ms < 0:
            raise ValueError("duration_ms must be a nonnegative integer")


@dataclass(frozen=True, slots=True)
class Evaluation:
    kind: EvaluationKind
    metric_name: str
    evaluator_version: str
    source: EvaluationSource
    evaluated_at: datetime
    status: EvaluationStatus
    score: float | None = None
    unit: str | None = None
    label: str | None = None
    reason: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.kind, EvaluationKind):
            raise ValueError("Invalid evaluation kind")
        if not isinstance(self.source, EvaluationSource):
            raise ValueError("Invalid evaluation source")
        if not isinstance(self.status, EvaluationStatus):
            raise ValueError("Invalid evaluation status")
        _require_text(metric_name=self.metric_name, evaluator_version=self.evaluator_version)
        object.__setattr__(self, "evaluated_at", normalize_utc(self.evaluated_at))
        if self.reason is not None:
            _require_text(reason=self.reason)
        if self.status is EvaluationStatus.UNKNOWN and self.reason is None:
            raise ValueError("An unknown assessment requires a reason")
        if self.status is not EvaluationStatus.KNOWN:
            if self.score is not None or self.unit is not None or self.label is not None:
                raise ValueError("Only known assessments can include a score, unit or label")
            return
        if self.label is None and self.score is None:
            raise ValueError("A known assessment requires a score or label")
        if self.label is not None:
            _require_text(label=self.label)
        if (self.score is None) != (self.unit is None):
            raise ValueError("A score and its unit must be provided together")
        if self.unit is not None:
            _require_text(unit=self.unit)
        if self.score is not None:
            try:
                valid = type(self.score) in (int, float) and isfinite(self.score)
            except OverflowError:
                valid = False
            if not valid:
                raise ValueError("score must be a finite number")


@dataclass(frozen=True, slots=True)
class Event:
    context: SourceContext
    schema_version: int
    event_id: str
    event_type: EventType
    workload_id: str
    release_id: str
    task_id: str
    run_id: str
    occurred_at: datetime
    execution: Execution | None = None
    evaluation: Evaluation | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.context, SourceContext):
            raise ValueError("A source context is required")
        if type(self.schema_version) is not int or self.schema_version != 1:
            raise ValueError("schema_version must be integer 1")
        _require_text(
            event_id=self.event_id,
            workload_id=self.workload_id,
            release_id=self.release_id,
            task_id=self.task_id,
            run_id=self.run_id,
        )
        object.__setattr__(self, "occurred_at", normalize_utc(self.occurred_at))
        if not isinstance(self.event_type, EventType):
            raise ValueError("Invalid event type")
        if self.event_type is EventType.RUN_COMPLETED:
            if not isinstance(self.execution, Execution) or self.evaluation is not None:
                raise ValueError("run.completed requires only an execution payload")
        elif self.event_type is EventType.EVALUATION_RECORDED:
            if not isinstance(self.evaluation, Evaluation) or self.execution is not None:
                raise ValueError("evaluation.recorded requires only an evaluation payload")
        elif self.execution is not None or self.evaluation is not None:
            raise ValueError("run.started cannot include an execution or evaluation")

    @property
    def event_key(self) -> EventKey:
        return EventKey(self.context.project_id, self.context.source_id, self.event_id)

    @property
    def run_key(self) -> RunKey:
        return RunKey(self.context.project_id, self.workload_id, self.run_id)
