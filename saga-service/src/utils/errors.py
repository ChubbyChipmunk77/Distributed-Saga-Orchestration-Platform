import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError
from starlette.exceptions import HTTPException

log = logging.getLogger("harmony.api")

class ApiError(HTTPException):
    def __init__(self, status_code: int, code: str, message: str, headers: dict | None = None):
        super().__init__(status_code=status_code, detail=message, headers=headers)
        self.code = code

def error_response(request: Request, status_code: int, code: str, message: str,
    headers: dict | None = None) -> JSONResponse:
    body = {"code": code, "message": message,
        "request_id": getattr(request.state, "request_id", None)}
    return JSONResponse({"error": body}, status_code=status_code, headers=headers)

def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(HTTPException)
    def http_error(request: Request, exc: HTTPException):
        code = getattr(exc, "code", "http_error")
        return error_response(request, exc.status_code, code, str(exc.detail), exc.headers)

    @app.exception_handler(RequestValidationError)
    def validation_error(request: Request, exc: RequestValidationError):
        first = exc.errors()[0]
        where = ".".join(str(part) for part in first["loc"])
        return error_response(request, 422, "validation_error", f"{where}: {first['msg']}")

    @app.exception_handler(OperationalError)
    def database_down(request: Request, exc: OperationalError):
        log.error("database unavailable: %s", exc.orig)
        return error_response(request, 503, "database_unavailable", "Try again shortly")
