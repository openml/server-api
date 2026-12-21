"""Make sure database transactions are committed *before* the response is sent.

Since FastAPI 0.118 the exit code of a `yield` dependency runs after the response is sent,
unless the dependency is declared with `scope="function"`.
Without it, clients may get a success response for data that is not (yet) saved.
"""

import ast
from collections.abc import AsyncGenerator, Callable, MutableMapping
from pathlib import Path
from typing import Annotated, Any

import httpx
import pytest
from fastapi import Depends, FastAPI

from routers.dependencies import expdb_session, fetch_user, userdb_session

SESSION_DEPENDENCIES = (expdb_session, userdb_session, fetch_user)
SOURCE_DIRECTORY = Path(__file__).parents[2] / "src"


@pytest.mark.parametrize(
    ("scope", "expected_sequence"),
    [
        ("function", ["start", "function", "end", "response"]),
        ("request", ["start", "function", "response", "end"]),
        (None, ["start", "function", "response", "end"]),  # default should be request scope
    ],
)
async def test_teardown_before_response(scope: str | None, expected_sequence: list[str]) -> None:
    """Tests the order in which dependencies' exit code is called by FastAPI.

    Since FastAPI 0.118 dependencies with yield run their exit code after the path
    operation completed (https://fastapi.tiangolo.com/release-notes/#01180-2025-09-29).
    However, for database connections this exit code includes committing to the database.
    This should happen *before* a response is sent, since otherwise we cannot know
    if the request succeeded. We can specify this behavior with the dependencies' scopes
    (https://fastapi.tiangolo.com/tutorial/dependencies/dependencies-with-yield/#early-exit-and-scope).
    See also #378, #379.
    """

    events = []

    async def record() -> AsyncGenerator[None]:
        events.append("start")
        yield
        events.append("end")

    app = FastAPI()

    @app.get("/foo")
    def foo(_: Annotated[None, Depends(record, scope=scope)]) -> None:
        events.append("function")

    async def spy(
        scope: MutableMapping[str, Any],
        receive: Callable[..., Any],
        send: Callable[..., Any],
    ) -> None:
        async def send_(message: MutableMapping[str, Any]) -> None:
            if message["type"] == "http.response.start":
                events.append("response")
            await send(message)

        await app(scope, receive, send_)

    transport = httpx.ASGITransport(app=spy, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        await client.get("/foo")
    assert events == expected_sequence


def test_session_dependencies_are_function_scoped() -> None:
    """Every `Depends` on a session (or user) dependency must have `scope="function"`.

    Use e.g. `Depends(expdb_session, scope="function")`, otherwise the transaction
    is committed after the response is sent.
    """
    names = {dependency.__name__ for dependency in SESSION_DEPENDENCIES}
    offenders = []
    for path in SOURCE_DIRECTORY.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if not (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "Depends"
                and node.args
                and isinstance(node.args[0], ast.Name)
                and node.args[0].id in names
            ):
                continue
            scope = next((kw.value for kw in node.keywords if kw.arg == "scope"), None)
            if not (isinstance(scope, ast.Constant) and scope.value == "function"):
                offenders.append(f"{path.relative_to(SOURCE_DIRECTORY)}:{node.lineno}")
    assert not offenders
