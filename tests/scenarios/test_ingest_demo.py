"""A01–A04 against the local API over real TCP, using only synthetic events."""

import asyncio
import json
import socket
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest
import uvicorn
from httpx2 import AsyncClient

pytestmark = pytest.mark.anyio
EXAMPLES = Path(__file__).resolve().parents[2] / "contracts/events/v1/examples"


@pytest.fixture
async def api() -> AsyncIterator[AsyncClient]:
    """Give each case a fresh server, an OS-assigned port and a private event store."""
    config = uvicorn.Config(
        "reliability.api.app:create_app", factory=True, access_log=False, log_config=None
    )
    server = uvicorn.Server(config)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        # Queue connections during startup without polling or releasing the selected port.
        listener.listen()
        url = f"http://127.0.0.1:{listener.getsockname()[1]}/v1/"
        task = asyncio.create_task(server.serve(sockets=[listener]))
        try:
            async with AsyncClient(base_url=url, trust_env=False, timeout=5) as client:
                yield client
        finally:
            server.should_exit = True
            await asyncio.wait_for(task, timeout=5)


def example(name: str) -> dict[str, Any]:
    body: dict[str, Any] = json.loads((EXAMPLES / f"{name}.json").read_bytes())
    return body


async def send(api: AsyncClient, name: str) -> None:
    body = example(name)
    response = await api.post("events", json=body)
    assert response.status_code == 201
    assert response.json()["event_id"] == body["event_id"]


async def read_run(api: AsyncClient, workload: str, run_id: str = "run-001") -> dict[str, Any]:
    response = await api.get(f"workloads/{workload}/runs/{run_id}")
    assert response.status_code == 200
    run: dict[str, Any] = response.json()
    assert (run["project_id"], run["workload_id"], run["run_id"]) == ("support", workload, run_id)
    return run


async def test_a01_workloads_and_retry(api: AsyncClient) -> None:
    invalid = example("rag-completed")
    del invalid["schema_version"]
    rejected = await api.post("events", json=invalid)
    assert rejected.status_code == 422
    assert rejected.json()["error"]["fields"] == ["schema_version"]
    missing = await api.get("workloads/rag-chatbot/runs/run-001")
    assert missing.status_code == 404

    for name in ("rag-completed", "batch-completed", "agent-timeout", "agent-retry-completed"):
        await send(api, name)
    rag = await read_run(api, "rag-chatbot")
    batch = await read_run(api, "ticket-batch")
    first = await read_run(api, "calendar-agent")
    retry = await read_run(api, "calendar-agent", "run-002")
    assert rag["execution"]["duration_ms"] == 1250
    assert batch["execution"]["duration_ms"] == 8
    assert first["task_id"] == retry["task_id"] == "appointment-017"
    assert [e["event_id"] for e in first["events"]] == ["evt-006"]
    assert [e["event_id"] for e in retry["events"]] == ["evt-007"]
    assert first["execution"]["status"] == "timeout"
    assert retry["execution"]["status"] == "success"
    assert first["business_outcome"]["status"] == retry["business_outcome"]["status"] == "pending"
    print(
        f"\nA01  RAG {rag['execution']['duration_ms']} ms, "
        f"batch {batch['execution']['duration_ms']} ms.\n"
        f"     Agent {first['task_id']} có hai lần chạy, {first['execution']['status']} → "
        f"{retry['execution']['status']}. Nghiệp vụ vẫn {retry['business_outcome']['status']}.\n"
        f"     Thiếu phiên bản HTTP {rejected.status_code}, tra lại HTTP {missing.status_code}."
    )


async def test_a02_concurrent_replay(api: AsyncClient) -> None:
    event = example("rag-completed")
    writes = await asyncio.gather(api.post("events", json=event), api.post("events", json=event))
    results = sorted((r.status_code, r.json()["result"]) for r in writes)
    assert results == [(200, "duplicate"), (201, "created")]
    run = await read_run(api, "rag-chatbot")
    (stored,) = run["events"]
    assert stored["event_id"] == event["event_id"]
    assert stored["task_id"] == run["task_id"] == event["task_id"]
    replay = await api.post("events", json=event)
    assert replay.status_code == 200
    assert await read_run(api, "rag-chatbot") == run
    print(
        f"\nA02  Hai lượt gửi đồng thời trả {results[0][0]} và {results[1][0]}. "
        f"{run['task_id']} giữ {len(run['events'])} sự kiện và giờ nhận đầu tiên."
    )


async def test_a03_conflict_and_workload_isolation(api: AsyncClient) -> None:
    await send(api, "rag-completed")
    await send(api, "batch-completed")
    rag = await read_run(api, "rag-chatbot")
    batch = await read_run(api, "ticket-batch")
    assert rag["run_id"] == batch["run_id"]
    assert [e["event_id"] for e in rag["events"]] == ["evt-002"]
    assert [e["event_id"] for e in batch["events"]] == ["evt-004"]

    changed = example("rag-completed")
    changed["execution"]["status"] = "error"
    conflict = await api.post("events", json=changed)
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "event_conflict"
    assert await read_run(api, "rag-chatbot") == rag
    assert await read_run(api, "ticket-batch") == batch
    print(
        f"\nA03  Đổi nội dung {changed['event_id']} trả HTTP {conflict.status_code}. "
        f"Cùng {rag['run_id']}, RAG giữ {rag['release_id']}, batch giữ {batch['release_id']}."
    )


async def test_a04_out_of_order_and_late_evidence(api: AsyncClient) -> None:
    await send(api, "rag-completed")
    await send(api, "batch-completed")
    initial = await read_run(api, "rag-chatbot")
    waiting = await read_run(api, "ticket-batch")
    assert initial["execution"]["started_at"] is None
    assert initial["ai_quality"]["status"] == "pending"
    assert waiting["business_outcome"]["status"] == "pending"

    await send(api, "rag-started")
    await send(api, "rag-evaluated")
    rag = await read_run(api, "rag-chatbot")
    assert rag["release_id"] == initial["release_id"] == "v1.2.0"
    assert rag["execution"]["started_at"] is not None
    assert rag["execution"]["status"] == "success"
    assert rag["events"][:1] == initial["events"]
    assert [e["event_id"] for e in rag["events"]] == ["evt-002", "evt-001", "evt-003"]
    (quality,) = rag["ai_quality"]["metrics"]
    assert (quality["metric_name"], quality["label"], quality["score"]) == (
        "groundedness",
        "fail",
        0.25,
    )
    assert rag["business_outcome"]["status"] == "pending"
    assert await read_run(api, "ticket-batch") == waiting

    await send(api, "batch-evaluated")
    batch = await read_run(api, "ticket-batch")
    assert batch["release_id"] == waiting["release_id"] == "classifier-v3"
    assert batch["events"][:1] == waiting["events"]
    assert [e["event_id"] for e in batch["events"]] == ["evt-004", "evt-005"]
    (outcome,) = batch["business_outcome"]["metrics"]
    assert outcome["label"] == "pass"
    assert batch["ai_quality"]["status"] == "pending"
    assert await read_run(api, "rag-chatbot") == rag
    print(
        f"\nA04  RAG chạy {rag['execution']['status']}, {quality['metric_name']} "
        f"{quality['label']} ({quality['score']}).\n     Nghiệp vụ batch "
        f"{waiting['business_outcome']['status']} → {outcome['label']} khi có nhãn."
    )
