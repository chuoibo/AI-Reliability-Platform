"""Public error format for the HTTP API."""

from fastapi.responses import JSONResponse
from pydantic import BaseModel


class ErrorDetail(BaseModel):
    code: str
    message: str
    fields: tuple[str, ...] = ()


class ErrorResponse(BaseModel):
    error: ErrorDetail


def error_response(
    status_code: int, code: str, message: str, *, fields: tuple[str, ...] = ()
) -> JSONResponse:
    error = ErrorDetail(code=code, message=message, fields=fields)
    return JSONResponse(ErrorResponse(error=error).model_dump(mode="json"), status_code=status_code)
