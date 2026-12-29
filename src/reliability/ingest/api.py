"""HTTP adapters for event ingestion and run lookup."""

from typing import Annotated

from fastapi import APIRouter, Body, Depends, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from reliability.api.errors import ErrorResponse, error_response
from reliability.ingest.application import get_run, ingest_event
from reliability.ingest.domain import RunKey, SourceContext
from reliability.ingest.ports import EventRepository, SaveResult
from reliability.ingest.schemas import (
    EvaluationRecorded,
    EventReceipt,
    EventV1,
    ExecutionV1,
    InapplicableEvaluation,
    LabelledEvaluation,
    NonBlank,
    RunCompleted,
    RunResponse,
    ScoredEvaluation,
    UnknownEvaluation,
)


async def get_source_context() -> SourceContext:
    """Fixed development identity. Replace with authentication before external use."""
    return SourceContext(project_id="support", source_id="local-dev")


Source = Annotated[SourceContext, Depends(get_source_context)]
EventInput = Annotated[
    EventV1,
    Body(
        openapi_examples={
            "completed": {
                "summary": "Completed RAG run",
                "value": {
                    "schema_version": 1,
                    "event_id": "evt-002",
                    "event_type": "run.completed",
                    "workload_id": "rag-chatbot",
                    "release_id": "v1.2.0",
                    "task_id": "task-001",
                    "run_id": "run-001",
                    "occurred_at": "2026-12-29T10:00:00Z",
                    "execution": {"status": "success", "duration_ms": 1250},
                },
            }
        }
    ),
]


def _evaluation_variant(body: object) -> str | None:
    """Select the relevant validation branch instead of exposing all union errors."""
    value = body.get("evaluation") if isinstance(body, dict) else None
    if not isinstance(value, dict):
        return None
    match value.get("status"):
        case "known":
            if "score" in value or "unit" in value:
                return ScoredEvaluation.__name__
            return LabelledEvaluation.__name__
        case "unknown":
            return UnknownEvaluation.__name__
        case "not_applicable":
            return InapplicableEvaluation.__name__
        case _:
            return None


async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Expose only declared field paths, never user values, arbitrary keys or model names."""
    fields: set[str] = set()
    variant = _evaluation_variant(exc.body)
    for error in exc.errors():
        if error["type"] in ("union_tag_invalid", "union_tag_not_found"):
            fields.add("event_type")
        match error["loc"]:
            case ("path", name) if name in ("workload_id", "run_id"):
                fields.add(name)
            case ("body", _, "execution", name) if name in ExecutionV1.model_fields:
                fields.add(f"execution.{name}")
            case ("body", _, "evaluation", model, name):
                if variant is None:
                    fields.add("evaluation.status")
                elif model == variant and name in ScoredEvaluation.model_fields:
                    fields.add(f"evaluation.{name}")
            case ("body", _, "evaluation", _):
                fields.add("evaluation")
            case ("body", _, name) if (
                name in RunCompleted.model_fields or name in EvaluationRecorded.model_fields
            ):
                fields.add(name)

    message = "Invalid event data" if request.method == "POST" else "Invalid run identifier"
    return error_response(422, "validation_error", message, fields=tuple(sorted(fields)))


def create_router(repository: EventRepository) -> APIRouter:
    router = APIRouter(
        prefix="/v1",
        tags=["Events and runs"],
        responses={422: {"model": ErrorResponse, "description": "Invalid input"}},
    )

    @router.post(
        "/events",
        status_code=201,
        response_model=EventReceipt,
        responses={
            200: {"model": EventReceipt, "description": "Already received"},
            409: {"model": ErrorResponse, "description": "Event or run conflict"},
            413: {"model": ErrorResponse, "description": "Request body too large"},
            503: {"model": ErrorResponse, "description": "Repository full"},
        },
    )
    async def post_event(
        body: EventInput, source: Source, response: Response
    ) -> EventReceipt | JSONResponse:
        """Accept one event from the local source."""
        event = body.to_domain(source)
        result = await ingest_event(repository, event)
        if result is SaveResult.EVENT_CONFLICT:
            return error_response(409, result, "Event ID already used with different content")
        if result is SaveResult.RUN_CONFLICT:
            return error_response(409, result, "Task or release does not match the run")
        if result is SaveResult.CAPACITY_EXCEEDED:
            return error_response(503, result, "Event repository is full")
        if result is SaveResult.DUPLICATE:
            response.status_code = 200
        return EventReceipt(
            result=result,
            event_id=event.event_id,
            workload_id=event.workload_id,
            run_id=event.run_id,
        )

    @router.get(
        "/workloads/{workload_id}/runs/{run_id}",
        response_model=RunResponse,
        responses={404: {"model": ErrorResponse, "description": "Run not found"}},
    )
    async def read_run(
        workload_id: NonBlank, run_id: NonBlank, source: Source
    ) -> RunResponse | JSONResponse:
        """Read a summary and the full event history within the current project."""
        summary = await get_run(repository, RunKey(source.project_id, workload_id, run_id))
        if summary is None:
            return error_response(404, "run_not_found", "Run not found")
        return RunResponse.from_summary(summary)

    return router
