"""Application factory for the Reliability API."""

from importlib.metadata import version

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException
from starlette.middleware.base import RequestResponseEndpoint

from reliability.api.errors import error_response
from reliability.ingest.adapters.memory import InMemoryEventRepository
from reliability.ingest.api import create_router, validation_error


def create_app(*, max_events: int = 10_000, max_request_bytes: int = 16 * 1024) -> FastAPI:
    """Create an independent application for one server or test."""
    if type(max_request_bytes) is not int or max_request_bytes <= 0:
        raise ValueError("max_request_bytes must be a positive integer")
    app = FastAPI(
        title="AI Reliability Platform",
        version=version("ai-reliability-platform"),
        description="Local use only. Synthetic data, fixed identity, no authentication.",
    )
    app.exception_handler(RequestValidationError)(validation_error)

    @app.middleware("http")
    async def normalize_body_limit(
        request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        # A declared oversized body can produce a plain-text 413 outside exception handlers.
        response = await call_next(request)
        if response.status_code == 413:
            return error_response(413, "payload_too_large", "Request body exceeds the size limit")
        return response

    @app.exception_handler(400)
    async def invalid_body(request: Request, exc: HTTPException) -> JSONResponse:
        # The JSON decoder reports malformed byte encodings as 400 before validation.
        if request.method == "POST" and isinstance(exc.__cause__, (ValueError, RecursionError)):
            return error_response(422, "validation_error", "Invalid event data")
        return error_response(400, "bad_request", "Bad request")

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        return error_response(500, "internal_error", "Internal server error")

    repository = InMemoryEventRepository(max_events=max_events)
    app.include_router(create_router(repository), max_body_size=max_request_bytes)
    return app
