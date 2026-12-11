"""JSON error responses for the Bond API."""
from __future__ import annotations

import logging

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)


def error_body(code: str, message: str) -> dict[str, dict[str, str]]:
    return {"error": {"code": code, "message": message}}


def _validation_message(exc: RequestValidationError) -> str:
    descriptions = {
        "missing": "es obligatorio",
        "string_type": "debe ser texto",
        "int_parsing": "debe ser un número entero",
        "int_type": "debe ser un número entero",
        "float_parsing": "debe ser un número",
        "float_type": "debe ser un número",
        "decimal_parsing": "debe ser un monto válido",
        "date_from_datetime_parsing": "debe ser una fecha válida",
        "date_parsing": "debe ser una fecha válida",
        "enum": "debe ser una opción válida",
        "json_invalid": "debe contener JSON válido",
    }
    details: list[str] = []
    for error in exc.errors():
        location = ".".join(str(part) for part in error["loc"] if part not in {"body", "query", "path", "header"})
        field = f"El campo {location}" if location else "La solicitud"
        details.append(f"{field} {descriptions.get(error['type'], 'tiene un formato no válido')}.")
    return " ".join(details) or "Los datos enviados no son válidos."


async def http_exception_handler(
    request: Request,
    exc: StarletteHTTPException,
) -> JSONResponse:
    del request
    status_messages = {
        400: ("bad_request", "La solicitud no es válida."),
        401: ("unauthorized", "Se requiere autorización."),
        403: ("forbidden", "No tienes permiso para realizar esta acción."),
        404: ("not_found", "El recurso solicitado no existe."),
        405: ("method_not_allowed", "Este método no está permitido."),
    }
    code, message = status_messages.get(
        exc.status_code,
        ("http_error", "No fue posible completar la solicitud."),
    )
    return JSONResponse(status_code=exc.status_code, content=error_body(code, message), headers=exc.headers)


async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    del request
    return JSONResponse(
        status_code=422,
        content=error_body("validation_error", _validation_message(exc)),
    )


async def internal_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    del request
    logger.error("Unhandled API exception: %s", type(exc).__name__)
    return JSONResponse(
        status_code=500,
        content=error_body("internal_server_error", "Ocurrió un error interno. Inténtalo de nuevo."),
    )
