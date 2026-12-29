from __future__ import annotations

from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime, timedelta, timezone
from math import inf, nan

import pytest

from reliability.ingest import domain as d

LOCAL_TIME = datetime(2026, 12, 29, 17, tzinfo=timezone(timedelta(hours=7)))
UTC_TIME = datetime(2026, 12, 29, 10, tzinfo=UTC)


def started() -> d.Event:
    return d.Event(
        context=d.SourceContext("support", "adapter"),
        schema_version=1,
        event_id="evt-1",
        event_type=d.EventType.RUN_STARTED,
        workload_id="rag",
        release_id="v1",
        task_id="task-1",
        run_id="run-1",
        occurred_at=LOCAL_TIME,
    )


def assessment() -> d.Evaluation:
    return d.Evaluation(
        kind=d.EvaluationKind.AI_QUALITY,
        metric_name="groundedness",
        evaluator_version="v1",
        source=d.EvaluationSource.HUMAN,
        evaluated_at=LOCAL_TIME,
        status=d.EvaluationStatus.KNOWN,
        label="fail",
    )


def test_event_and_run_keys_have_different_scopes() -> None:
    event = started()
    assert event.event_key == d.EventKey("support", "adapter", "evt-1")
    assert event.run_key == d.RunKey("support", "rag", "run-1")

    other_source = replace(event, context=d.SourceContext("support", "reviewer"))
    assert other_source.event_key != event.event_key
    assert other_source.run_key == event.run_key

    batch = replace(event, workload_id="batch")
    assert batch.event_key == event.event_key
    assert batch.run_key != event.run_key

    other_project = replace(event, context=d.SourceContext("sales", "adapter"))
    assert other_project.event_key != event.event_key
    assert other_project.run_key != event.run_key


def test_retry_preserves_task_but_changes_run() -> None:
    event = started()
    retry = replace(event, event_id="evt-2", run_id="run-2")
    assert retry.task_id == event.task_id
    assert retry.run_key != event.run_key
    assert len({event.event_key, retry.event_key, event.event_key}) == 2


def test_event_and_nested_values_are_immutable() -> None:
    event = replace(started(), event_type=d.EventType.EVALUATION_RECORDED, evaluation=assessment())
    values = [(event, "run_id"), (event.context, "project_id"), (event.evaluation, "label")]
    for obj, name in values:
        with pytest.raises(FrozenInstanceError):
            setattr(obj, name, "changed")


def test_timestamps_are_normalized_to_utc_and_naive_values_are_rejected() -> None:
    event, evaluation = started(), assessment()
    assert event.occurred_at.tzinfo is UTC and event.occurred_at == UTC_TIME
    assert evaluation.evaluated_at.tzinfo is UTC and evaluation.evaluated_at == UTC_TIME
    with pytest.raises(ValueError):
        replace(event, occurred_at=UTC_TIME.replace(tzinfo=None))
    with pytest.raises(ValueError):
        replace(evaluation, evaluated_at=UTC_TIME.replace(tzinfo=None))


@pytest.mark.parametrize("blank", ["", " \t"])
def test_identity_and_criteria_cannot_be_blank(blank: str) -> None:
    with pytest.raises(ValueError):
        d.SourceContext(blank, "source")
    with pytest.raises(ValueError):
        d.SourceContext("project", blank)
    with pytest.raises(ValueError):
        d.EventKey("project", "source", blank)
    with pytest.raises(ValueError):
        d.RunKey("project", blank, "run")
    with pytest.raises(ValueError):
        replace(started(), event_id=blank)
    with pytest.raises(ValueError):
        replace(started(), workload_id=blank)
    with pytest.raises(ValueError):
        replace(started(), run_id=blank)
    with pytest.raises(ValueError):
        replace(started(), task_id=blank)
    with pytest.raises(ValueError):
        replace(started(), release_id=blank)
    with pytest.raises(ValueError):
        replace(assessment(), metric_name=blank)
    with pytest.raises(ValueError):
        replace(assessment(), evaluator_version=blank)
    with pytest.raises(ValueError):
        replace(assessment(), label=blank)


def test_event_requires_the_payload_for_its_type_only() -> None:
    start = started()
    execution = d.Execution(d.ExecutionStatus.TIMEOUT, 0)
    with pytest.raises(ValueError):
        replace(start, execution=execution)
    with pytest.raises(ValueError):
        replace(start, event_type=d.EventType.RUN_COMPLETED)
    with pytest.raises(ValueError):
        replace(start, event_type=d.EventType.EVALUATION_RECORDED)
    completed = replace(start, event_type=d.EventType.RUN_COMPLETED, execution=execution)
    with pytest.raises(ValueError):
        replace(completed, evaluation=assessment())


@pytest.mark.parametrize("version", [0, 2, True])
def test_version_must_be_integer_one(version: int) -> None:
    with pytest.raises(ValueError):
        replace(started(), schema_version=version)


@pytest.mark.parametrize("duration", [-1, False])
def test_duration_must_be_a_nonnegative_integer(duration: int) -> None:
    with pytest.raises(ValueError):
        d.Execution(d.ExecutionStatus.SUCCESS, duration)


def test_missing_score_is_distinct_from_zero_and_scores_have_no_global_range() -> None:
    evaluation = assessment()
    assert evaluation.score is None
    for score in [0, -2.5, 95]:
        measured = replace(evaluation, score=score, unit="points", label=None)
        assert measured.score == score
    with pytest.raises(ValueError):
        replace(evaluation, label=None)
    with pytest.raises(ValueError):
        replace(evaluation, score=0)
    with pytest.raises(ValueError):
        replace(evaluation, unit="ratio")
    with pytest.raises(ValueError):
        replace(evaluation, score=0, unit=" ")


@pytest.mark.parametrize("score", [nan, inf, -inf, True, pytest.param(10**400, id="overflow")])
def test_score_must_be_a_finite_number(score: float) -> None:
    with pytest.raises(ValueError):
        replace(assessment(), score=score, unit="ratio")


def test_unknown_requires_reason_and_cannot_claim_a_result() -> None:
    unknown = replace(
        assessment(), status=d.EvaluationStatus.UNKNOWN, label=None, reason="missing reference"
    )
    assert unknown.score is None and unknown.label is None
    for reason in (None, " "):
        with pytest.raises(ValueError):
            replace(unknown, reason=reason)
    skipped = replace(unknown, status=d.EvaluationStatus.NOT_APPLICABLE, reason=None)
    for evaluation in (unknown, skipped):
        with pytest.raises(ValueError):
            replace(evaluation, label="fail")
        with pytest.raises(ValueError):
            replace(evaluation, score=0, unit="points")
