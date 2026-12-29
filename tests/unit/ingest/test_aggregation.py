from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from reliability.ingest import domain as d
from reliability.ingest.aggregation import aggregate_run
from reliability.ingest.ports import StoredEvent

START = datetime(2026, 12, 29, 10, tzinfo=UTC)
END = START + timedelta(seconds=3)
RECEIVED = END + timedelta(days=1)
STARTED = d.Event(
    context=d.SourceContext("support", "lab"),
    schema_version=1,
    event_id="start",
    event_type=d.EventType.RUN_STARTED,
    workload_id="rag",
    release_id="v1",
    task_id="task-1",
    run_id="run-1",
    occurred_at=START,
)


def completed(status: d.ExecutionStatus = d.ExecutionStatus.SUCCESS) -> d.Event:
    return replace(
        STARTED,
        event_id="end",
        event_type=d.EventType.RUN_COMPLETED,
        occurred_at=END,
        execution=d.Execution(status, 1250),
    )


def test_missing_and_running_runs_are_distinct() -> None:
    assert aggregate_run(()) is None
    summary = aggregate_run((StoredEvent(STARTED, RECEIVED),))
    assert summary is not None
    assert (summary.project_id, summary.workload_id, summary.run_id) == ("support", "rag", "run-1")
    assert (summary.task_id, summary.release_id) == ("task-1", "v1")
    assert summary.execution.status == "running"
    assert summary.execution.started_at == START
    assert summary.execution.completed_at is None
    assert summary.execution.duration_ms is None


@pytest.mark.parametrize("status", list(d.ExecutionStatus))
def test_late_start_fills_the_gap_without_changing_the_reported_result(
    status: d.ExecutionStatus,
) -> None:
    end = StoredEvent(completed(status), RECEIVED)
    start = StoredEvent(STARTED, RECEIVED + timedelta(seconds=1))
    partial = aggregate_run((end,))
    assert partial is not None
    assert partial.execution.status == status
    assert partial.execution.started_at is None
    assert partial.execution.completed_at == END
    assert partial.execution.duration_ms == 1250

    late = aggregate_run((end, start))
    ordered = aggregate_run((start, end))
    assert late is not None and ordered is not None
    assert late.execution == ordered.execution == replace(partial.execution, started_at=START)
    assert late.events == (end, start)
    assert ordered.events == (start, end)


def test_conflicting_completions_are_unknown_in_either_order() -> None:
    success = StoredEvent(completed(), RECEIVED)
    timeout = StoredEvent(
        replace(
            completed(d.ExecutionStatus.TIMEOUT),
            event_id="timeout",
            occurred_at=END + timedelta(seconds=1),
        ),
        RECEIVED,
    )
    for events in ((success, timeout), (timeout, success)):
        summary = aggregate_run(events)
        assert summary is not None
        assert summary.execution.status == "unknown"
        assert summary.execution.duration_ms is None
        assert summary.execution.completed_at is None
        assert summary.events == events


def test_consistent_reports_use_the_earliest_start_and_latest_completion() -> None:
    event = completed()
    later = END + timedelta(seconds=1)
    other = replace(
        event,
        event_id="second-end",
        context=d.SourceContext("support", "observer"),
        occurred_at=later,
    )
    second_start = replace(
        STARTED, event_id="another-start", occurred_at=START + timedelta(seconds=1)
    )
    records = tuple(StoredEvent(item, RECEIVED) for item in (other, second_start, STARTED, event))
    summary = aggregate_run(records)
    assert summary is not None
    assert summary.execution.status == "success"
    assert summary.execution.started_at == START
    assert summary.execution.completed_at == later
    assert summary.execution.duration_ms == 1250
    assert summary.events == records


def test_conflicting_durations_cannot_supply_a_single_execution_result() -> None:
    other = replace(
        completed(), event_id="second-end", execution=d.Execution(d.ExecutionStatus.SUCCESS, 0)
    )
    summary = aggregate_run((StoredEvent(completed(), RECEIVED), StoredEvent(other, RECEIVED)))
    assert summary is not None
    assert summary.execution.status == "unknown"
    assert summary.execution.duration_ms is None


@pytest.mark.parametrize(
    "other",
    [
        replace(completed(), context=d.SourceContext("another", "lab")),
        replace(completed(), workload_id="another"),
        replace(completed(), run_id="another"),
        replace(completed(), task_id="another"),
        replace(completed(), release_id="another"),
    ],
)
def test_mixed_snapshots_cannot_be_presented_as_one_run(other: d.Event) -> None:
    with pytest.raises(ValueError):
        aggregate_run((StoredEvent(STARTED, RECEIVED), StoredEvent(other, RECEIVED)))


QUALITY = d.Evaluation(
    kind=d.EvaluationKind.AI_QUALITY,
    metric_name="groundedness",
    evaluator_version="1",
    source=d.EvaluationSource.HUMAN,
    evaluated_at=END,
    status=d.EvaluationStatus.KNOWN,
    label="fail",
)


def evaluated(event_id: str, value: d.Evaluation) -> StoredEvent:
    event = replace(
        STARTED,
        event_id=event_id,
        event_type=d.EventType.EVALUATION_RECORDED,
        evaluation=value,
        occurred_at=value.evaluated_at,
    )
    return StoredEvent(event, RECEIVED)


def test_evaluation_alone_is_evidence_only_for_its_kind() -> None:
    score = replace(QUALITY, label=None, score=0.0, unit="ratio")
    summary = aggregate_run((evaluated("score", score),))
    assert summary is not None
    assert summary.execution.status == "unknown"
    assert summary.execution.started_at is summary.execution.completed_at is None
    assert summary.business_outcome.status == "pending"
    assert summary.business_outcome.metrics == ()
    assert summary.ai_quality.status == "recorded"
    (metric,) = summary.ai_quality.metrics
    assert metric.status is d.EvaluationStatus.KNOWN
    assert (metric.score, metric.unit, metric.label) == (0.0, "ratio", None)


def test_metrics_are_independent_by_kind_name_and_version() -> None:
    records = (
        evaluated("a", QUALITY),
        evaluated("b", replace(QUALITY, metric_name="relevance", label="pass")),
        evaluated("c", replace(QUALITY, evaluator_version="2", label="pass")),
        evaluated("d", replace(QUALITY, kind=d.EvaluationKind.BUSINESS_OUTCOME, label="pass")),
    )
    summary = aggregate_run(records)
    reverse = aggregate_run(records[::-1])
    assert summary is not None and reverse is not None
    assert summary.ai_quality == reverse.ai_quality
    assert [(m.metric_name, m.evaluator_version, m.label) for m in summary.ai_quality.metrics] == [
        ("groundedness", "1", "fail"),
        ("groundedness", "2", "pass"),
        ("relevance", "1", "pass"),
    ]
    (outcome,) = summary.business_outcome.metrics
    assert outcome.label == "pass"
    assert outcome.status is d.EvaluationStatus.KNOWN


@pytest.mark.parametrize("status", [d.EvaluationStatus.UNKNOWN, d.EvaluationStatus.NOT_APPLICABLE])
def test_explicit_assessment_status_and_reason_are_preserved(status: d.EvaluationStatus) -> None:
    assessment = replace(QUALITY, status=status, label=None, reason="No matching reference")
    summary = aggregate_run((evaluated("review", assessment),))
    assert summary is not None
    (metric,) = summary.ai_quality.metrics
    assert metric.status is status
    assert metric.reason == assessment.reason
    assert (metric.label, metric.score, metric.unit) == (None, None, None)


@pytest.mark.parametrize(
    "alternative",
    [
        replace(QUALITY, label="pass"),
        replace(QUALITY, score=0.75, unit="ratio"),
        replace(QUALITY, score=0.25, unit="percent"),
        replace(QUALITY, status=d.EvaluationStatus.NOT_APPLICABLE, label=None),
    ],
)
def test_conflicting_assessments_keep_history_and_do_not_pick_a_winner(
    alternative: d.Evaluation,
) -> None:
    first = evaluated("initial", replace(QUALITY, score=0.25, unit="ratio"))
    second = evaluated("revision", alternative)
    for records in ((first, second), (second, first)):
        summary = aggregate_run(records)
        assert summary is not None
        (metric,) = summary.ai_quality.metrics
        assert metric.status is d.EvaluationStatus.UNKNOWN
        assert metric.reason
        assert (metric.label, metric.score, metric.unit) == (None, None, None)
        assert summary.events == records


def test_agreeing_sources_keep_their_provenance_despite_execution_conflict() -> None:
    review = replace(QUALITY, source=d.EvaluationSource.RULE, evaluated_at=END + timedelta(hours=1))
    records = (
        StoredEvent(completed(), RECEIVED),
        StoredEvent(replace(completed(d.ExecutionStatus.ERROR), event_id="err"), RECEIVED),
        evaluated("first", QUALITY),
        evaluated("second", review),
    )
    summary = aggregate_run(records)
    assert summary is not None
    assert summary.execution.status == "unknown"
    (metric,) = summary.ai_quality.metrics
    assert metric.status is d.EvaluationStatus.KNOWN
    assert metric.label == "fail"
    assert summary.events == records


def test_complementary_score_and_label_preserve_both_sources() -> None:
    score = replace(QUALITY, source=d.EvaluationSource.RULE, label=None, score=0.25, unit="ratio")
    records = (evaluated("score", score), evaluated("label", QUALITY))
    for events in (records, records[::-1]):
        summary = aggregate_run(events)
        assert summary is not None
        (metric,) = summary.ai_quality.metrics
        assert metric.status is d.EvaluationStatus.KNOWN
        assert (metric.score, metric.unit, metric.label) == (0.25, "ratio", "fail")
        assert summary.events == events
