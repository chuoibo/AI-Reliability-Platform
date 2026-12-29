from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from httpx2 import ASGITransport, AsyncClient

from reliability.api.app import create_app

CONTENT = (
    Path(__file__).resolve().parents[2] / "contracts/events/v1/examples/rag-started.json"
).read_bytes()
HEADERS = {"Content-Type": "application/json"}
EVENTS = "/v1/events"
RUN = "/v1/workloads/rag-chatbot/runs/run-001"


def test_default_limit_counts_bytes_and_stops_before_json_validation() -> None:
    limit = 16 * 1024
    with TestClient(create_app()) as client:
        response = client.post(EVENTS, content=b"!" * (limit + 1), headers=HEADERS)
        assert response.status_code == 413
        assert response.json()["error"]["code"] == "payload_too_large"
        assert client.get(RUN).status_code == 404
        assert client.post(EVENTS, content=CONTENT.ljust(limit), headers=HEADERS).status_code == 201


@pytest.mark.anyio
@pytest.mark.parametrize("length", [None, "1"])
async def test_streamed_body_stops_at_first_oversized_chunk(length: str | None) -> None:
    async def chunks() -> AsyncIterator[bytes]:
        yield CONTENT
        yield b" "
        pytest.fail("Read past the configured limit")

    headers = HEADERS.copy()
    if length is not None:
        headers["Content-Length"] = length
    transport = ASGITransport(app=create_app(max_request_bytes=len(CONTENT)))
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(EVENTS, content=chunks(), headers=headers)
        assert response.status_code == 413
        assert response.json()["error"]["code"] == "payload_too_large"
        assert (await client.get(RUN)).status_code == 404


@pytest.mark.parametrize("limit", [0, -1, True, 2.5])
def test_request_limit_must_be_a_positive_integer(limit: int) -> None:
    with pytest.raises(ValueError, match="max_request_bytes"):
        create_app(max_request_bytes=limit)
