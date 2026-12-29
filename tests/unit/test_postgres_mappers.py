"""Preserve every v1 variant through the persistence representation."""

import json
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from reliability.ingest.adapters.mappers import event_values, run_values, stored_event
from reliability.ingest.domain import SourceContext
from reliability.ingest.ports import RepositoryError, StoredEvent
from reliability.ingest.schemas import EventV1

EXAMPLES = Path(__file__).resolve().parents[2] / "contracts/events/v1/examples"


def record(path: Path) -> StoredEvent:
    event = EventV1.model_validate_json(path.read_bytes()).to_domain(
        SourceContext("sandbox", "lab")
    )
    return StoredEvent(event, datetime(2026, 12, 29, tzinfo=UTC))


@pytest.mark.parametrize("path", sorted(EXAMPLES.glob("*.json")), ids=lambda path: path.stem)
def test_round_trip_v1(path: Path) -> None:
    original = record(path)
    row = {**run_values(original.event), **event_values(original)}
    row["payload"] = json.loads(json.dumps(row["payload"]))
    assert stored_event(row) == original


def test_zero_score_and_nullable_fields() -> None:
    original = record(EXAMPLES / "rag-evaluated.json")
    evaluation = original.event.evaluation
    assert evaluation
    event = replace(original.event, evaluation=replace(evaluation, score=0, label=None))
    updated = replace(original, event=event)
    assert stored_event({**run_values(event), **event_values(updated)}) == updated


def test_corrupt_payload_is_redacted() -> None:
    original = record(EXAMPLES / "rag-completed.json")
    row = {**run_values(original.event), **event_values(original)}
    row["payload"] = {"execution": {"status": "private-marker", "duration_ms": 2}}
    with pytest.raises(RepositoryError) as error:
        stored_event(row)
    assert "private-marker" not in str(error.value)
