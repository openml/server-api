"""Utility functions for logging."""

import sys
import time
import uuid
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING

from loguru import logger

from config import LoggingConfiguration
from routers.dependencies import API_KEY_HEADER_FIELD

if TYPE_CHECKING:
    from starlette.datastructures import Headers
    from starlette.requests import Request
    from starlette.responses import Response


def setup_log_sinks(*configurations: LoggingConfiguration) -> None:
    """Configure loguru based on app configuration."""
    for sink_configuration in configurations:
        conf = sink_configuration.model_dump()
        logger.info("Configuring sink", **conf)
        sink = conf.pop("sink")
        if sink == "sys.stderr":
            sink = sys.stderr
            # defaults may be provided for rotation and retention,
            # but they are not valid options for stderr logging.
            conf.pop("rotation", None)
            conf.pop("retention", None)
            conf.pop("compression", None)
        # `diagnose` writes the values of local variables to the log when an exception
        # is logged, which may include sensitive data such as API keys.
        logger.add(sink, diagnose=False, **conf)


async def add_request_context_to_log(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    """Add a unique request id to each log call."""
    identifier = uuid.uuid4().hex
    # Also store it on the request, for code that runs outside of this logging context.
    request.state.request_id = identifier
    with logger.contextualize(
        request_id=identifier,
        method=request.method,
        path=request.url.path,
    ):
        return await call_next(request)


async def log_request_duration(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    """Log the process and wallclock time for each call.

    Reported times cannot be attributed solely to processing the request.
    As multiple requests can be handled concurrently in the same process,
    process time may be spent on other requests as well. The same goes for
    wallclock time, which is additionally influenced by e.g., context switches.
    """
    start_mono_ns = time.monotonic_ns()
    start_process_ns = time.process_time_ns()
    response: Response = await call_next(request)

    duration_mono_ns = time.monotonic_ns() - start_mono_ns
    duration_process_ns = time.process_time_ns() - start_process_ns
    logger.info(
        "Request took {mono_ms} ms wallclock time (process time {process_ms} ms)",
        mono_ms=int(duration_mono_ns / 1_000_000),
        process_ms=int(duration_process_ns / 1_000_000),
        wallclock_time_ns=duration_mono_ns,
        process_time_ns=duration_process_ns,
        status=response.status_code,
    )
    return response


def _sanitize_headers_for_logging(headers: Headers) -> dict[str, str]:
    """Remove or mask sensitive information from HTTP headers."""
    copy = dict(headers.items())
    api_field = API_KEY_HEADER_FIELD.lower()
    if api_field in copy:
        copy[api_field] = _mask_api_key(copy[api_field])
    return copy


def _mask_api_key(key: str, min_characters_masked: int = 4, max_characters_shown: int = 4) -> str:
    if min_characters_masked <= 0:
        msg = f"min_characters_masked must be greater than 0, is {min_characters_masked!r}"
        raise ValueError(msg)
    if max_characters_shown < 0:
        msg = f"max_characters_shown must be at least 0, is {max_characters_shown!r}"
        raise ValueError(msg)
    # the number of characters to keep is chosen for no particular reason
    if len(key) <= min_characters_masked:
        return "*" * len(key)
    mask = "*" * max(min_characters_masked, len(key) - max_characters_shown)
    return mask + key[len(mask) :]


async def request_response_logger(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    """Log the incoming request and outgoing response, or the exception if there is none."""
    logger.info(
        "request",
        url=request.url,
        headers=_sanitize_headers_for_logging(request.headers),
        cookies=request.cookies,
        path_params=request.path_params,
        query_params=request.query_params,
    )
    try:
        response: Response = await call_next(request)
    except Exception:
        # The exception handler runs outside of the middleware, so we log it here
        # to make sure that the log entry has the context of the request.
        logger.exception("Unhandled exception while processing the request.")
        raise
    logger.info(
        "response",
        status_code=response.status_code,
        headers=_sanitize_headers_for_logging(response.headers),
        media_type=response.media_type,
    )
    return response
