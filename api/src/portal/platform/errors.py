"""Errores de la API en formato RFC 9457 ("problem details").

Todos los errores salen con el mismo formato JSON (`application/problem+json`),
así el frontend y las Functions los leen siempre igual:
  title/detail: texto en español para mostrar a la persona
  code:         identificador estable en inglés para que el código decida qué hacer
  trace_id:     para encontrar la petición en los logs
"""

from collections.abc import Mapping
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError

PROBLEM_JSON = "application/problem+json"

# (código HTTP, título, detalle) de cada error conocido.
Problem = tuple[int, str, str]


def _trace_id(request: Request) -> str:
    # Si la petición ya trae un identificador de traza (cabecera estándar traceparent),
    # lo reutilizamos para poder seguirla entre servicios. Si no, generamos uno.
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
    """Error que se puede lanzar desde cualquier punto y se convierte en una respuesta HTTP."""

    def __init__(self, status: int, code: str, title: str, detail: str) -> None:
        self.status, self.code, self.title, self.detail = status, code, title, detail


def install_error_handlers(app: FastAPI, domain_problems: Mapping[type[Exception], Problem]) -> None:
    """Conecta cada tipo de excepción con su respuesta HTTP.

    `domain_problems` viene de cada módulo (por ejemplo, invoices/router.py): así la plataforma
    no necesita conocer las reglas de negocio de nadie.
    """

    @app.exception_handler(ProblemError)
    def handle_problem(request: Request, exc: ProblemError) -> JSONResponse:
        return problem_response(request, exc.status, exc.code, exc.title, exc.detail)

    # FastAPI lanza esta excepción cuando el cuerpo o las cabeceras no cumplen el esquema.
    @app.exception_handler(RequestValidationError)
    def handle_validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        return problem_response(
            request, 422, "validation_error", "Solicitud no válida", "Revisa los datos enviados."
        )

    # Si la base no responde, avisamos 503 con Retry-After. Quien llama (por ejemplo la Function)
    # entiende que es temporal y reintenta más tarde.
    @app.exception_handler(OperationalError)
    def handle_database_unavailable(request: Request, exc: OperationalError) -> JSONResponse:
        return problem_response(
            request, 503, "database_unavailable", "Servicio no disponible",
            "No fue posible completar la operación. Inténtalo de nuevo en unos segundos.",
            headers={"Retry-After": "5"},
        )

    for exception_type, (status, title, detail) in domain_problems.items():
        # Los valores por defecto (status=status, ...) fijan los datos de ESTA vuelta del ciclo.
        # Sin ellos, todas las funciones usarían los de la última vuelta (error clásico en Python).
        def handle(request: Request, exc: Exception, status=status, title=title, detail=detail) -> JSONResponse:
            return problem_response(request, status, getattr(exc, "code"), title, detail)

        app.add_exception_handler(exception_type, handle)
