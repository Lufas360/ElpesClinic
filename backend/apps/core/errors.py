"""The one error format every API response uses (R-ARCH-API):

    {"error": {"code": "validation_error", "message": "…", "details": {...}}}

Services raise the exceptions below (or Django/DRF ones); views never build error bodies.
"""

import logging

from django.core.exceptions import PermissionDenied
from django.http import Http404
from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

logger = logging.getLogger("apps.api")


class ConflictError(exceptions.APIException):
    """The resource changed since the client read it, or a retry key was reused differently."""

    status_code = status.HTTP_409_CONFLICT
    default_code = "conflict"
    default_detail = "O registo foi alterado entretanto. Atualize e tente novamente."


class DomainError(exceptions.APIException):
    """A business rule refused the request. Pass a stable `code` the UI can switch on."""

    status_code = status.HTTP_400_BAD_REQUEST
    default_code = "domain_error"


class OutcomeUnknown(exceptions.APIException):
    """A provider never said whether it did what was asked. Not a 4xx, which would say that it
    didn't: the page has to ask for the very same thing again (R-PROVIDER-WRITES)."""

    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_code = "outcome_unknown"
    default_detail = "Não foi possível confirmar se ficou feito. Confirme antes de repetir."


class NotImplementedYet(exceptions.APIException):
    status_code = status.HTTP_501_NOT_IMPLEMENTED
    default_code = "not_implemented"
    default_detail = "Esta funcionalidade ainda não está disponível."


CODES = {
    exceptions.ValidationError: "validation_error",
    exceptions.ParseError: "invalid_request",
    exceptions.NotAuthenticated: "not_authenticated",
    exceptions.AuthenticationFailed: "not_authenticated",
    exceptions.PermissionDenied: "permission_denied",
    exceptions.NotFound: "not_found",
    exceptions.MethodNotAllowed: "method_not_allowed",
    exceptions.UnsupportedMediaType: "unsupported_media_type",
    exceptions.Throttled: "rate_limited",
}

MESSAGES = {
    "validation_error": "Alguns campos não são válidos.",
    "invalid_request": "O pedido não é JSON válido.",
    "not_authenticated": "Inicie sessão para continuar.",
    "permission_denied": "Não tem permissão para esta ação.",
    "not_found": "Não encontrado.",
    "method_not_allowed": "Método não permitido.",
    "server_error": "Ocorreu um erro inesperado. Tente novamente.",
}


def error_body(code: str, message: str, details: dict | list | None = None) -> dict:
    return {"error": {"code": code, "message": message, "details": details or {}}}


def exception_handler(exc, context):
    if isinstance(exc, NotImplementedError):
        exc = NotImplementedYet()
    elif isinstance(exc, Http404):
        exc = exceptions.NotFound()
    elif isinstance(exc, PermissionDenied):
        exc = exceptions.PermissionDenied()

    response = drf_exception_handler(exc, context)
    if response is None:
        return _server_error(exc, context)

    code = next((c for cls, c in CODES.items() if isinstance(exc, cls)), None)
    code = code or getattr(exc, "default_code", "error")
    if isinstance(exc, DomainError | ConflictError):
        # DomainError({"code": …, "message": …}) or DomainError("…", code="…")
        if isinstance(exc.detail, dict):
            code = str(exc.detail.get("code", code))
        else:
            code = getattr(exc.detail, "code", None) or code

    if isinstance(exc, exceptions.ValidationError):
        message, details = MESSAGES[code], exc.detail
    else:
        message = MESSAGES.get(code) or _detail_text(exc.detail)
        details = {}
    response.data = error_body(code, message, details)
    return response


def _detail_text(detail) -> str:
    if isinstance(detail, dict):
        return str(detail.get("message", ""))
    return str(detail)


def _walk(tb):
    # Frame locations only: source lines and messages can contain personal data.
    while tb is not None:
        yield tb.tb_frame, tb.tb_lineno
        tb = tb.tb_next


def _server_error(exc, context):
    # Log where it failed, never the exception message: it can carry personal data (R-PII).
    request = context.get("request")
    route = getattr(getattr(request, "resolver_match", None), "route", "?")
    frames = "\n".join(
        f"  {frame.f_code.co_filename}:{lineno} in {frame.f_code.co_name}"
        for frame, lineno in _walk(exc.__traceback__)
    )
    logger.error("Unhandled %s on %s %s\n%s", type(exc).__name__, request.method, route, frames)
    return Response(
        error_body("server_error", MESSAGES["server_error"]),
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )
