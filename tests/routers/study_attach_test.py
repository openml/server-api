from http import HTTPStatus
from typing import TYPE_CHECKING

import pytest
from sqlalchemy import text

from core.errors import StudyConflictError
from core.types import Identifier
from routers.dependencies import API_KEY_HEADER_FIELD
from routers.schemas.study import StudyType
from tests.users import ApiKey

if TYPE_CHECKING:
    import httpx
    from sqlalchemy.ext.asyncio import AsyncSession


async def _attach_tasks_to_study(
    study_id: Identifier,
    task_ids: list[Identifier],
    api_key: str,
    py_api: httpx.AsyncClient,
    expdb_session: AsyncSession,
) -> httpx.Response:
    # Adding requires the study to be in preparation,
    # but the current snapshot has no in-preparation studies.
    await expdb_session.execute(
        text("UPDATE study SET status = 'in_preparation' WHERE id = :study_id"),
        params={"study_id": study_id},
    )
    return await py_api.post(
        "/studies/attach",
        json={"study_id": study_id, "entity_ids": task_ids},
        headers={API_KEY_HEADER_FIELD: api_key},
    )


@pytest.mark.mut
async def test_attach_task_to_study(py_api: httpx.AsyncClient, expdb_session: AsyncSession) -> None:
    response = await _attach_tasks_to_study(
        study_id=1,
        task_ids=[2, 3, 4],
        api_key=ApiKey.ADMIN,
        py_api=py_api,
        expdb_session=expdb_session,
    )
    assert response.status_code == HTTPStatus.OK, response.content
    assert response.json() == {"study_id": 1, "main_entity_type": StudyType.TASK}


@pytest.mark.mut
async def test_attach_task_to_study_needs_owner(
    py_api: httpx.AsyncClient, expdb_session: AsyncSession
) -> None:
    await expdb_session.execute(text("UPDATE study SET status = 'in_preparation' WHERE id = 1"))
    response = await _attach_tasks_to_study(
        study_id=1,
        task_ids=[2, 3, 4],
        api_key=ApiKey.OWNER_USER,
        py_api=py_api,
        expdb_session=expdb_session,
    )
    assert response.status_code == HTTPStatus.FORBIDDEN, response.content


@pytest.mark.mut
async def test_attach_task_to_study_already_linked_raises(
    py_api: httpx.AsyncClient,
    expdb_session: AsyncSession,
) -> None:
    await expdb_session.execute(text("UPDATE study SET status = 'in_preparation' WHERE id = 1"))
    response = await _attach_tasks_to_study(
        study_id=1,
        task_ids=[1, 3, 4],
        api_key=ApiKey.ADMIN,
        py_api=py_api,
        expdb_session=expdb_session,
    )
    assert response.status_code == HTTPStatus.CONFLICT, response.content
    assert response.headers["content-type"] == "application/problem+json"
    error = response.json()
    assert error["type"] == StudyConflictError.uri
    assert error["detail"] == "Task 1 is already attached to study 1."


@pytest.mark.mut
async def test_attach_task_to_study_but_task_not_exist_raises(
    py_api: httpx.AsyncClient,
    expdb_session: AsyncSession,
) -> None:
    await expdb_session.execute(text("UPDATE study SET status = 'in_preparation' WHERE id = 1"))
    response = await _attach_tasks_to_study(
        study_id=1,
        task_ids=[80123, 78914],
        api_key=ApiKey.ADMIN,
        py_api=py_api,
        expdb_session=expdb_session,
    )
    assert response.status_code == HTTPStatus.CONFLICT
    assert response.headers["content-type"] == "application/problem+json"
    error = response.json()
    assert error["type"] == StudyConflictError.uri
    assert error["detail"] == "One or more of the tasks do not exist."
