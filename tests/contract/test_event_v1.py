import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import jsonschema_rs
import pytest
from pydantic import ValidationError

from reliability.ingest import domain as d
from reliability.ingest import schemas

CONTRACT = Path(__file__).resolve().parents[2] / "contracts/events/v1"
CONTEXT = d.SourceContext("support", "lab")
SCHEMA_FILE = CONTRACT / "event.schema.json"


def example(name: str) -> dict[str, Any]:
    body: dict[str, Any] = json.loads((CONTRACT / "examples" / f"{name}.json").read_bytes())
    return body


@pytest.fixture(scope="module")
def validator() -> jsonschema_rs.Validator:
    return jsonschema_rs.Draft202012Validator(
        json.loads(SCHEMA_FILE.read_bytes()), validate_formats=True, offline=True
    )


def test_checked_in_schema_matches_the_input_model() -> None:
    exported = json.loads(SCHEMA_FILE.read_bytes())
    assert exported == schemas.EventV1.model_json_schema()


def test_agent_retry_is_a_new_run_of_the_same_task(validator: jsonschema_rs.Validator) -> None:
    first = example("agent-timeout")
    retry = example("agent-retry-completed")
    validator.validate(first)
    validator.validate(retry)
    attempt = schemas.EventV1.model_validate(first).to_domain(CONTEXT)
    recovered = schemas.EventV1.model_validate(retry).to_domain(CONTEXT)

    assert attempt.workload_id == recovered.workload_id == "calendar-agent"
    assert attempt.task_id == recovered.task_id
    assert attempt.event_key != recovered.event_key
    assert attempt.run_key != recovered.run_key
    assert attempt.execution == d.Execution(d.ExecutionStatus.TIMEOUT, 2000)
    assert recovered.execution == d.Execution(d.ExecutionStatus.SUCCESS, 90)
    assert recovered.occurred_at > attempt.occurred_at
    assert attempt.evaluation is None and recovered.evaluation is None


def test_examples_preserve_identity_execution_and_independent_assessments(
    validator: jsonschema_rs.Validator,
) -> None:
    def read(name: str) -> d.Event:
        body = example(name)
        validator.validate(body)
        event = schemas.EventV1.model_validate_json(json.dumps(body)).to_domain(CONTEXT)
        assert event.event_key == d.EventKey("support", "lab", body["event_id"])
        assert event.task_id == body["task_id"]
        assert event.release_id == body["release_id"]
        return event

    start = read("rag-started")
    rag, quality = read("rag-completed"), read("rag-evaluated")
    batch, outcome = read("batch-completed"), read("batch-evaluated")

    assert start.event_type is d.EventType.RUN_STARTED
    assert start.run_key == rag.run_key == quality.run_key
    assert rag.execution == d.Execution(d.ExecutionStatus.SUCCESS, 1250)
    assert rag.evaluation is None
    assert quality.evaluation == d.Evaluation(
        kind=d.EvaluationKind.AI_QUALITY,
        metric_name="groundedness",
        evaluator_version="1.0",
        source=d.EvaluationSource.HUMAN,
        evaluated_at=datetime(2026, 12, 29, 10, 0, 59, tzinfo=UTC),
        status=d.EvaluationStatus.KNOWN,
        score=0.25,
        unit="ratio",
        label="fail",
    )
    assert batch.run_id == rag.run_id and batch.run_key != rag.run_key
    assert batch.run_key == outcome.run_key
    assert batch.occurred_at == datetime(2026, 12, 29, 10, 5, tzinfo=UTC)
    assert outcome.evaluation is not None
    assert outcome.evaluation.kind is d.EvaluationKind.BUSINESS_OUTCOME
    assert outcome.evaluation.evaluated_at.tzinfo is UTC
    assert outcome.evaluation.score is None and outcome.evaluation.label == "pass"


@pytest.mark.parametrize("status", ["success", "timeout", "error", "cancelled"])
def test_terminal_execution_statuses_accept_zero_duration(
    validator: jsonschema_rs.Validator, status: str
) -> None:
    body = example("batch-completed")
    body["execution"] = {"status": status, "duration_ms": 0}
    validator.validate(body)
    event = schemas.EventV1.model_validate(body).to_domain(CONTEXT)
    assert event.execution == d.Execution(d.ExecutionStatus(status), 0)


@pytest.mark.parametrize(
    "result",
    [
        {"status": "known", "score": 0, "unit": "points"},
        {"status": "known", "score": -3.5, "unit": "points"},
        {"status": "unknown", "reason": "reference unavailable"},
        {"status": "not_applicable"},
    ],
)
def test_result_variants(validator: jsonschema_rs.Validator, result: dict[str, object]) -> None:
    body = example("batch-evaluated")
    del body["evaluation"]["label"]
    body["evaluation"].update(result)
    validator.validate(body)
    value = schemas.EventV1.model_validate_json(json.dumps(body)).to_domain(CONTEXT).evaluation
    assert value is not None
    assert value.status == result["status"]
    assert value.score == result.get("score")
    assert value.unit == result.get("unit")
    assert value.reason == result.get("reason")
    assert value.label is None


@pytest.mark.parametrize(
    ("name", "field", "value"),
    [
        ("rag-started", "schema_version", True),
        ("rag-started", "schema_version", 2),
        ("rag-started", "schema_version", "1"),
        ("rag-started", "event_id", ""),
        ("rag-started", "task_id", "  "),
        ("rag-started", "workload_id", None),
        ("rag-started", "event_type", "run.failed"),
        ("rag-started", "occurred_at", "2026-12-29T10:00:00"),
        ("rag-started", "occurred_at", "2026-02-30T10:00:00Z"),
        ("rag-started", "occurred_at", "2026-12-29T10:00:00.0000001Z"),
        ("rag-started", "occurred_at", 1700000000),
        ("rag-started", "occurred_at", "1700000000"),
        ("rag-started", "project_id", "spoofed"),
        ("rag-started", "source_id", "spoofed"),
        ("rag-started", "received_at", "2026-12-29T10:00:00Z"),
        ("rag-started", "execution", {"status": "success", "duration_ms": 1}),
        ("rag-completed", "event_type", "evaluation.recorded"),
        ("rag-completed", "execution.duration_ms", -1),
        ("rag-completed", "execution.duration_ms", True),
        ("rag-completed", "execution.duration_ms", 0.5),
        ("rag-completed", "execution.duration_ms", "1"),
        ("rag-completed", "execution.status", "running"),
        ("rag-completed", "execution.prompt", "forbidden"),
        ("rag-evaluated", "evaluation.source", "unverified"),
        ("rag-evaluated", "evaluation.kind", "execution"),
        ("rag-evaluated", "evaluation.evaluator_version", "\t"),
        ("rag-evaluated", "evaluation.evaluated_at", "2026-12-29"),
        ("rag-evaluated", "evaluation.score", "0.5"),
        ("rag-evaluated", "evaluation.score", False),
        ("rag-evaluated", "evaluation.unit", " "),
        ("rag-evaluated", "evaluation.label", " "),
        ("rag-evaluated", "evaluation.status", "pending"),
        ("rag-evaluated", "evaluation.status", "not_applicable"),
        ("batch-evaluated", "evaluation.score", 0),
        ("batch-evaluated", "evaluation.unit", "ratio"),
        ("batch-evaluated", "evaluation.status", "unknown"),
        ("batch-evaluated", "evaluation.extra", 1),
    ],
)
def test_invalid_input_is_rejected_by_both_contracts(
    validator: jsonschema_rs.Validator, name: str, field: str, value: object
) -> None:
    body = example(name)
    parent, _, key = field.rpartition(".")
    target = body[parent] if parent else body
    target[key] = value
    assert not validator.is_valid(body)
    with pytest.raises(ValidationError):
        schemas.EventV1.model_validate_json(json.dumps(body))


@pytest.mark.parametrize(
    ("name", "key"),
    [
        ("rag-started", "schema_version"),
        ("rag-completed", "execution"),
        ("rag-evaluated", "evaluation"),
    ],
)
def test_missing_required_fields(validator: jsonschema_rs.Validator, name: str, key: str) -> None:
    body = example(name)
    del body[key]
    assert not validator.is_valid(body)
    with pytest.raises(ValidationError):
        schemas.EventV1.model_validate(body)


def test_unknown_without_a_reason_is_rejected(validator: jsonschema_rs.Validator) -> None:
    body = example("batch-evaluated")
    del body["evaluation"]["label"]
    body["evaluation"]["status"] = "unknown"
    assert not validator.is_valid(body)
    with pytest.raises(ValidationError):
        schemas.EventV1.model_validate(body)


def test_equivalent_instants_produce_the_same_domain_event() -> None:
    body = example("rag-completed")
    original = schemas.EventV1.model_validate(body).to_domain(CONTEXT)
    body["occurred_at"] = "2026-12-29T17:00:00+07:00"
    assert schemas.EventV1.model_validate(body).to_domain(CONTEXT) == original


@pytest.mark.parametrize("score", [float("nan"), float("inf"), float("-inf")])
def test_non_finite_score_is_rejected_before_mapping(score: float) -> None:
    body = example("rag-evaluated")
    body["evaluation"]["score"] = score
    with pytest.raises(ValidationError):
        schemas.EventV1.model_validate(body)
