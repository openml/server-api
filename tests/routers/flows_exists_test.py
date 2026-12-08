import asyncio
import re
from http import HTTPStatus
from typing import TYPE_CHECKING

import pytest

from core.errors import FlowNotFoundError
from core.types import Identifier
from routers.flows import flow_exists
from tests.conftest import Flow

if TYPE_CHECKING:
    import httpx
    from pytest_mock import MockerFixture
    from sqlalchemy.ext.asyncio import AsyncSession


async def test_flow_exists(flow: Flow, py_api: httpx.AsyncClient) -> None:
    response = await py_api.get(f"/flows/exists/{flow.name}/{flow.external_version}")
    assert response.status_code == HTTPStatus.OK
    assert response.json() == {"flow_id": flow.id}


async def test_flow_exists_not_exists(py_api: httpx.AsyncClient) -> None:
    name, version = "foo", "bar"
    response = await py_api.get(f"/flows/exists/{name}/{version}")
    assert response.status_code == HTTPStatus.NOT_FOUND
    assert response.headers["content-type"] == "application/problem+json"
    error = response.json()
    assert error["type"] == FlowNotFoundError.uri
    assert name in error["detail"]
    assert version in error["detail"]


@pytest.mark.parametrize(
    ("name", "external_version"),
    [
        ("a", "b"),
        ("c", "d"),
    ],
)
async def test_flow_exists_calls_db_correctly(
    name: str,
    external_version: str,
    expdb_session: AsyncSession,
    mocker: MockerFixture,
) -> None:
    mocked_db = mocker.patch(
        "database.flows.get_by_name",
        new_callable=mocker.AsyncMock,
        return_value=mocker.MagicMock(visibility="public"),
    )
    await flow_exists(name, external_version, expdb_session)
    mocked_db.assert_called_once_with(
        name=name,
        external_version=external_version,
        expdb=mocker.ANY,
    )


@pytest.mark.parametrize(
    "flow_id",
    [1, 2],
)
async def test_flow_exists_processes_found(
    flow_id: Identifier,
    mocker: MockerFixture,
    expdb_session: AsyncSession,
) -> None:
    fake_flow = mocker.MagicMock(id=flow_id, visibility="public")
    mocker.patch(
        "database.flows.get_by_name",
        new_callable=mocker.AsyncMock,
        return_value=fake_flow,
    )
    response = await flow_exists("name", "external_version", expdb_session)
    assert response == {"flow_id": fake_flow.id}


async def test_flow_exists_handles_flow_not_found(
    mocker: MockerFixture, expdb_session: AsyncSession
) -> None:
    mocker.patch("database.flows.get_by_name", return_value=None)
    with pytest.raises(FlowNotFoundError) as error:
        await flow_exists("foo", "bar", expdb_session)
    assert error.value.status_code == HTTPStatus.NOT_FOUND
    assert error.value.uri == FlowNotFoundError.uri


# -- migration tests --


async def test_flow_exists_not(
    py_api: httpx.AsyncClient,
    php_api: httpx.AsyncClient,
) -> None:
    path = "exists/foo/bar"
    py_response, php_response = await asyncio.gather(
        py_api.get(f"/flows/{path}"),
        php_api.get(f"/flow/{path}"),
    )

    assert py_response.status_code == HTTPStatus.NOT_FOUND
    assert php_response.status_code == HTTPStatus.OK

    assert php_response.json() == {"flow_exists": {"exists": "false", "id": str(-1)}}
    # RFC 9457: Python API now returns problem+json format
    error = py_response.json()
    assert re.match(
        pattern=r"Flow with name \S+ and external version \S+ not found.",
        string=error["detail"],
    )


@pytest.mark.mut
async def test_flow_exists_migration(
    persisted_flow: Flow,
    py_api: httpx.AsyncClient,
    php_api: httpx.AsyncClient,
) -> None:
    path = f"exists/{persisted_flow.name}/{persisted_flow.external_version}"
    py_response, php_response = await asyncio.gather(
        py_api.get(f"/flows/{path}"),
        php_api.get(f"/flow/{path}"),
    )

    assert py_response.status_code == php_response.status_code, php_response.content

    expect_php = {"flow_exists": {"exists": "true", "id": str(persisted_flow.id)}}
    assert php_response.json() == expect_php
    assert py_response.json() == {"flow_id": persisted_flow.id}
