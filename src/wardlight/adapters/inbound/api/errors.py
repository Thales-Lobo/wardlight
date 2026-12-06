"""Error responses: domain errors to HTTP, and validation errors that never echo request input."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from wardlight.domain.errors import NotFoundError
from wardlight.domain.recording import RecordingFormatError
from wardlight.domain.secrets import InvalidSecretError, SecretStoreUnavailableError

_NOT_FOUND = 404
_UNPROCESSABLE = 422
_UNAVAILABLE = 503
_SAFE_KEYS = ("type", "loc", "msg")


async def _validation_error(_: Request, exc: Exception) -> JSONResponse:
    errors = exc.errors() if isinstance(exc, RequestValidationError) else []
    safe = [{key: error[key] for key in _SAFE_KEYS if key in error} for error in errors]
    return JSONResponse({"detail": safe}, _UNPROCESSABLE)


async def _invalid_secret(_: Request, exc: Exception) -> JSONResponse:
    reason = exc.reason if isinstance(exc, InvalidSecretError) else "invalid value"
    return JSONResponse({"detail": reason}, _UNPROCESSABLE)


async def _store_unavailable(_: Request, exc: Exception) -> JSONResponse:
    return JSONResponse({"detail": str(exc)}, _UNAVAILABLE)


async def _not_found(_: Request, exc: Exception) -> JSONResponse:
    return JSONResponse({"detail": str(exc)}, _NOT_FOUND)


async def _bad_recording(_: Request, exc: Exception) -> JSONResponse:
    return JSONResponse({"detail": str(exc)}, _UNPROCESSABLE)


def install_error_handlers(api: FastAPI) -> None:
    """Register the handlers (request bodies may hold secrets: never return `input`)."""
    api.add_exception_handler(RequestValidationError, _validation_error)
    api.add_exception_handler(InvalidSecretError, _invalid_secret)
    api.add_exception_handler(SecretStoreUnavailableError, _store_unavailable)
    api.add_exception_handler(NotFoundError, _not_found)
    api.add_exception_handler(RecordingFormatError, _bad_recording)
