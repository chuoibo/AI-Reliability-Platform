"""Exercise the public event and run endpoints through ASGI."""

import asyncio
import json
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx2 import ASGITransport, AsyncClient

from reliability.api.app import create_app
from reliability.ingest.api import get_source_context
from reliability.ingest.domain import SourceContext

EXAMPLES = Path(__file__).resolve().parents[2] / "contracts/events/v1/examples"
POST = "/v1/events"
RAG = "/v1/workloads/rag-chatbot/runs/run-001"
BATCH = "/v1/workloads/ticket-batch/runs/run-001"


def example(name: str) -> dict[str, Any]:
    body: dict[str, Any] = json.loads((EXAMPLES / f"{name}.json").read_bytes())
    return body


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app()) as session:
        yield session


def test_writes_report_creation_replay_and_both_conflicts(client: TestClient) -> None:
    event = example("rag-completed")
    receipt = {"event_id": "evt-002", "workload_id": "rag-chatbot", "run_id": "run-001"}
    created = client.post(POST, json=event)
    assert created.status_code == 201
    assert created.json() == {"result": "created", **receipt}
    original = client.get(RAG).json()
    replay = client.post(POST, json=event | {"occurred_at": "2026-12-29T17:00:00+07:00"})
    assert replay.status_code == 200
    assert replay.json() == {"result": "duplicate", **receipt}

    changed = event | {"release_id": "another-release"}
    for body, code in (
        (changed, "event_conflict"),
        (changed | {"event_id": "other-id"}, "run_conflict"),
    ):
        response = client.post(POST, json=body)
        assert response.status_code == 409
        assert response.json()["error"]["code"] == code
    assert client.get(RAG).json() == original
    assert len(original["events"]) == 1


def test_all_five_examples_keep_late_evidence_and_workloads_separate(client: TestClient) -> None:
    missing = client.get(RAG)
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "run_not_found"
    for name in ("rag-completed", "batch-completed"):
        assert client.post(POST, json=example(name)).status_code == 201

    before = client.get(BATCH).json()
    assert before["business_outcome"] == {"status": "pending", "metrics": []}
    assert before["ai_quality"] == before["business_outcome"]
    assert before["execution"]["duration_ms"] == 8
    for name in ("rag-evaluated", "rag-started"):
        assert client.post(POST, json=example(name)).status_code == 201
    response = client.get(RAG)
    assert response.status_code == 200
    run = response.json()
    assert run["project_id"] == "support"
    assert (run["task_id"], run["release_id"]) == ("task-001", "v1.2.0")
    assert run["execution"]["status"] == "success"
    assert run["execution"]["duration_ms"] == 1250
    assert datetime.fromisoformat(run["execution"]["started_at"]) == datetime.fromisoformat(
        example("rag-started")["occurred_at"]
    )
    assert run["business_outcome"]["status"] == "pending"
    assert run["ai_quality"]["status"] == "recorded"
    (metric,) = run["ai_quality"]["metrics"]
    assert (metric["metric_name"], metric["evaluator_version"]) == ("groundedness", "1.0")
    assert (metric["status"], metric["label"], metric["score"]) == ("known", "fail", 0.25)

    history = run["events"]
    assert [item["event_id"] for item in history] == ["evt-002", "evt-003", "evt-001"]
    assert history[0]["execution"] == example("rag-completed")["execution"]
    assert history[1]["evaluation"]["source"] == "human"
    assert history[1]["evaluation"]["evaluated_at"] == "2026-12-29T10:00:59Z"
    assert history[1]["occurred_at"] == "2026-12-29T10:01:00Z"
    for item in history:
        assert item["source_id"] == "local-dev"
        assert datetime.fromisoformat(item["received_at"]).tzinfo is UTC

    assert client.get(BATCH).json() == before
    assert client.post(POST, json=example("batch-evaluated")).status_code == 201
    batch = client.get(BATCH).json()
    assert batch["business_outcome"]["metrics"][0]["label"] == "pass"
    assert batch["ai_quality"]["status"] == "pending"
    assert client.get(RAG).json() == run


def test_conflicting_reviews_keep_both_original_values(client: TestClient) -> None:
    first = example("rag-evaluated")
    second = first | {"event_id": "review-2", "evaluation": first["evaluation"] | {"label": "pass"}}
    for review in (first, second):
        assert client.post(POST, json=review).status_code == 201
    run = client.get(RAG).json()
    assert run["execution"]["status"] == "unknown"
    assert run["ai_quality"]["metrics"][0]["status"] == "unknown"
    assert [item["evaluation"]["label"] for item in run["events"]] == ["fail", "pass"]


def test_app_instances_do_not_share_events(client: TestClient) -> None:
    assert client.post(POST, json=example("rag-completed")).status_code == 201
    with TestClient(create_app()) as other:
        assert other.get(RAG).status_code == 404


@pytest.mark.anyio
async def test_concurrent_replays_create_one_event() -> None:
    transport = ASGITransport(app=create_app())
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        event = example("rag-started")
        responses = await asyncio.gather(*(client.post(POST, json=event) for _ in range(100)))
        codes = [response.status_code for response in responses]
        assert codes.count(201) == 1
        assert codes.count(200) == 99
        assert len((await client.get(RAG)).json()["events"]) == 1


def test_only_server_identity_controls_write_and_read_scope() -> None:
    app = create_app()
    event = example("rag-completed")
    with TestClient(app) as client:
        headers = {"X-Project-ID": "other", "X-Source-ID": "spoofed"}
        assert client.post(POST, json=event, headers=headers).status_code == 201
        original = client.get(RAG).json()
        assert original["project_id"] == "support"
        assert original["events"][0]["source_id"] == "local-dev"
        app.dependency_overrides[get_source_context] = lambda: SourceContext("other", "local-dev")
        outside = client.get(
            RAG, params={"project_id": "support"}, headers={"X-Project-ID": "support"}
        )
        assert outside.status_code == 404
        assert outside.json() == client.get(BATCH).json()
        assert client.post(POST, json=event | {"task_id": "other-task"}).status_code == 201
        assert client.get(RAG).json()["task_id"] == "other-task"
        app.dependency_overrides.clear()
        assert client.get(RAG).json() == original


def test_capacity_rejects_only_new_writes() -> None:
    with TestClient(create_app(max_events=1)) as client:
        event = example("rag-started")
        assert client.post(POST, json=event).status_code == 201
        full = client.post(POST, json=example("batch-completed"))
        assert full.status_code == 503
        assert full.json()["error"]["code"] == "capacity_exceeded"
        assert client.get(BATCH).status_code == 404
        assert client.post(POST, json=event).status_code == 200
        assert client.post(POST, json=event | {"release_id": "other"}).status_code == 409
        assert client.get(RAG).json()["execution"]["status"] == "running"


@pytest.mark.parametrize("key", ["project_id", "source_id", "received_at", "private-test-key"])
def test_extra_fields_are_rejected_without_echoing_keys_or_values(
    client: TestClient, caplog: pytest.LogCaptureFixture, key: str
) -> None:
    marker = "synthetic-input-marker"
    response = client.post(POST, json=example("rag-started") | {key: marker})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert key not in response.text
    assert marker not in response.text + caplog.text
    assert client.get(RAG).status_code == 404


@pytest.mark.parametrize(
    ("body", "field"),
    [
        (
            {k: v for k, v in example("rag-completed").items() if k != "schema_version"},
            "schema_version",
        ),
        (example("rag-started") | {"event_type": "synthetic-input-marker"}, "event_type"),
        (
            example("rag-completed") | {"execution": {"status": "success", "duration_ms": -1}},
            "execution.duration_ms",
        ),
        (
            example("rag-evaluated")
            | {
                "evaluation": example("rag-evaluated")["evaluation"]
                | {"score": "synthetic-input-marker"}
            },
            "evaluation.score",
        ),
    ],
)
def test_validation_names_only_the_invalid_public_field(
    client: TestClient, body: dict[str, Any], field: str
) -> None:
    response = client.post(POST, json=body)
    assert response.status_code == 422
    assert response.json() == {
        "error": {"code": "validation_error", "message": "Invalid event data", "fields": [field]}
    }
    assert client.get(RAG).status_code == 404


@pytest.mark.parametrize("payload", [b'{"synthetic-input-marker":', b"\xff", b""])
def test_invalid_json_never_echoes_the_body(client: TestClient, payload: bytes) -> None:
    response = client.post(POST, content=payload, headers={"Content-Type": "application/json"})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert "synthetic-input-marker" not in response.text


def test_blank_path_ids_do_not_reach_the_domain(client: TestClient) -> None:
    invalid = client.get("/v1/workloads/%20/runs/%20")
    assert invalid.status_code == 422
    assert set(invalid.json()["error"]["fields"]) == {"workload_id", "run_id"}


def test_internal_exception_details_are_not_sent_to_the_client() -> None:
    def unavailable_source() -> SourceContext:
        raise RuntimeError("synthetic-internal-detail")

    app = create_app()
    app.dependency_overrides[get_source_context] = unavailable_source
    with TestClient(app, raise_server_exceptions=False) as client:
        result = client.get(RAG)
        assert result.status_code == 500
        assert result.json()["error"]["code"] == "internal_error"
        assert "synthetic-internal-detail" not in result.text


def test_swagger_example_can_be_submitted_and_read_back(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    body = spec["paths"][POST]["post"]["requestBody"]["content"]["application/json"]
    sample = body["examples"]["completed"]["value"]
    assert sample == example("rag-completed")
    assert client.post(POST, json=sample).status_code == 201
    assert client.get(RAG).json()["execution"]["status"] == "success"


def test_openapi_documents_requests_and_the_actual_response_models(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    post = spec["paths"][POST]["post"]
    read = spec["paths"]["/v1/workloads/{workload_id}/runs/{run_id}"]["get"]
    assert post["requestBody"]["content"]["application/json"]["schema"]["$ref"].endswith("/EventV1")
    assert set(post["responses"]) == {"200", "201", "409", "413", "422", "503"}
    assert set(read["responses"]) == {"200", "404", "422"}
    for operation, success in ((post, "EventReceipt"), (read, "RunResponse")):
        for status, response in operation["responses"].items():
            name = success if status.startswith("2") else "ErrorResponse"
            assert response["content"]["application/json"]["schema"]["$ref"].endswith("/" + name)
