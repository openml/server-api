"""Tests what happens when a request fails with an exception we did not anticipate."""

import json
from http import HTTPStatus
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple

import httpx
import pytest
from loguru import logger

from config import LoggingConfiguration
from core.logging import setup_log_sinks
from routers.dependencies import API_KEY_HEADER_FIELD, userdb_session

if TYPE_CHECKING:
    from fastapi import FastAPI
    from sqlalchemy.ext.asyncio import AsyncSession

API_KEY = "0123456789abcdef0123456789abcdef"


class FailedRequest(NamedTuple):
    response: httpx.Response
    log: str

    @property
    def log_entries(self) -> list[dict[str, Any]]:
        """Log entries that belong to the request."""
        entries = [json.loads(line) for line in self.log.splitlines()]
        request_id = self.response.json()["request_id"]
        return [e for e in entries if e["record"]["extra"].get("request_id") == request_id]


@pytest.fixture
async def failed_request(
    app: FastAPI,
    expdb_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> FailedRequest:
    # There is no `users` table in the expdb database, so looking up the user fails.
    monkeypatch.setitem(app.dependency_overrides, userdb_session, lambda: expdb_session)

    log_file = tmp_path / "test.log"
    previous_sink = logger.add(lambda _: None)
    setup_log_sinks(LoggingConfiguration(sink=str(log_file), level="DEBUG", compression=None))

    # By default, the transport raises the exception instead of returning the response.
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/datasets/1", headers={API_KEY_HEADER_FIELD: API_KEY})

    await logger.complete()
    logger.remove(previous_sink)
    logger.remove(previous_sink + 1)  # sink identifiers are sequential
    return FailedRequest(response, log_file.read_text())


async def test_unhandled_exception_response(failed_request: FailedRequest) -> None:
    response = failed_request.response
    assert response.status_code == HTTPStatus.INTERNAL_SERVER_ERROR
    assert response.headers["content-type"] == "application/problem+json"
    body = response.json()
    assert body.pop("request_id")
    assert body == {
        "type": "https://openml.org/problems/internal-error",
        "title": "Internal Server Error",
        "status": HTTPStatus.INTERNAL_SERVER_ERROR,
        "detail": "An unexpected error occurred.",
    }


async def test_unhandled_exception_is_logged_with_request_context(
    failed_request: FailedRequest,
) -> None:
    (error,) = [e for e in failed_request.log_entries if e["record"]["level"]["name"] == "ERROR"]
    assert error["record"]["extra"]["path"] == "/datasets/1"
    assert error["record"]["exception"]["type"] == "ProgrammingError"
    assert "Traceback" in error["text"]


async def test_unhandled_exception_log_does_not_contain_api_key(
    failed_request: FailedRequest,
) -> None:
    assert "session_hash" in failed_request.log, "The failing query should be in the log."
    assert API_KEY not in failed_request.log
