from collections.abc import Mapping
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError

PROBLEM_JSON = "application/problem+json"

Problem = tuple[int, str, str]


def _trace_id(request: Request) -> str:
    traceparent = request.headers.get("traceparent", "")
    parts = traceparent.split("-")
    return parts[1] if len(parts) == 4 else uuid4().hex


def problem_response(
    request: Request, status: int, code: str, title: str, detail: str, headers: dict[str, str] | None = None
) -> JSONResponse:
    body = {
        "type": "about:blank",
        "title": title,
        "status": status,
        "detail": detail,
        "code": code,
        "trace_id": _trace_id(request),
    }
    return JSONResponse(body, status_code=status, media_type=PROBLEM_JSON, headers=headers)


class ProblemError(Exception):
    def __init__(self, status: int, code: str, title: str, detail: str) -> None:
        self.status, self.code, self.title, self.detail = status, code, title, detail


def install_error_handlers(app: FastAPI, domain_problems: Mapping[type[Exception], Problem]) -> None:
    @app.exception_handler(ProblemError)
    def handle_problem(request: Request, exc: ProblemError) -> JSONResponse:
        return problem_response(request, exc.status, exc.code, exc.title, exc.detail)

    @app.exception_handler(RequestValidationError)
    def handle_validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        return problem_response(
            request, 422, "validation_error", "Solicitud no válida", "Revisa los datos enviados."
        )

    @app.exception_handler(OperationalError)
    def handle_database_unavailable(request: Request, exc: OperationalError) -> JSONResponse:
        return problem_response(
            request, 503, "database_unavailable", "Servicio no disponible",
            "No fue posible completar la operación. Inténtalo de nuevo en unos segundos.",
            headers={"Retry-After": "5"},
        )

    for exception_type, (status, title, detail) in domain_problems.items():
        def handle(request: Request, exc: Exception, status=status, title=title, detail=detail) -> JSONResponse:
            return problem_response(request, status, getattr(exc, "code"), title, detail)

        app.add_exception_handler(exception_type, handle)
