from http import HTTPStatus
from typing import TYPE_CHECKING

import pytest

from core.errors import TASK_NOT_FOUND_DURING_TAG, TagAlreadyExistsError, TaskNotFoundError
from core.types import Identifier
from database.tasks import get_tags
from database.users import User
from routers.dependencies import API_KEY_HEADER_FIELD
from routers.tasks import tag_task
from tests import constants
from tests.conftest import TaskFactory
from tests.routers.tag_test_helper import assert_tag_response_is_identical
from tests.users import ADMIN_USER, OWNER_USER, SOME_USER, ApiKey

if TYPE_CHECKING:
    import httpx
    from sqlalchemy.ext.asyncio import AsyncSession


@pytest.mark.parametrize(
    "key",
    [None, ApiKey.INVALID],
    ids=["no authentication", "invalid key"],
)
async def test_task_tag_rejects_unauthorized(key: ApiKey, py_api: httpx.AsyncClient) -> None:
    headers = {} if key is None else {API_KEY_HEADER_FIELD: key}
    any_task_id = 1
    response = await py_api.post(
        "/tasks/tag",
        json={"task_id": any_task_id, "tag": "test"},
        headers=headers,
    )
    assert response.status_code == HTTPStatus.UNAUTHORIZED


# ── Direct call tests: tag_task ──


@pytest.mark.mut
@pytest.mark.parametrize(
    "user",
    [ADMIN_USER, SOME_USER, OWNER_USER],
    ids=["administrator", "non-owner", "owner"],
)
async def test_task_tag(user: User, expdb_session: AsyncSession, task_factory: TaskFactory) -> None:
    tag = "test_task_tag"
    task = await task_factory()
    result = await tag_task(task_id=task.id, tag=tag, user=user, expdb_session=expdb_session)
    assert result == {"task_tag": {"id": str(task.id), "tag": [tag]}}

    tags = await get_tags(task_id=task.id, session=expdb_session)
    assert tag in [t.tag for t in tags]


@pytest.mark.mut
async def test_task_tag_returns_existing_tags(
    task_factory: TaskFactory, expdb_session: AsyncSession
) -> None:
    task = await task_factory()
    await tag_task(task_id=task.id, tag="first", user=ADMIN_USER, expdb_session=expdb_session)
    result = await tag_task(
        task_id=task.id, tag="second", user=ADMIN_USER, expdb_session=expdb_session
    )
    assert result == {"task_tag": {"id": str(task.id), "tag": ["first", "second"]}}


@pytest.mark.mut
async def test_task_tag_fails_if_tag_exists(
    expdb_session: AsyncSession, task_factory: TaskFactory
) -> None:
    tag = "fails_if_exist"
    task = await task_factory()
    await tag_task(task_id=task.id, tag=tag, user=ADMIN_USER, expdb_session=expdb_session)

    with pytest.raises(TagAlreadyExistsError) as e:
        await tag_task(task_id=task.id, tag=tag, user=ADMIN_USER, expdb_session=expdb_session)
    assert str(task.id) in e.value.detail
    assert tag in e.value.detail


async def test_task_tag_fails_if_task_does_not_exist(expdb_session: AsyncSession) -> None:
    task_id = 1_000_000
    with pytest.raises(TaskNotFoundError) as e:
        await tag_task(task_id=task_id, tag="foo", user=ADMIN_USER, expdb_session=expdb_session)
    assert str(task_id) in e.value.detail
    task_not_found_in_tag_endpoint = TASK_NOT_FOUND_DURING_TAG
    assert e.value.code == task_not_found_in_tag_endpoint


# -- migration tests --


@pytest.mark.mut
@pytest.mark.parametrize(
    "task_id",
    [
        *range(1, 10),
        101,
        constants.ENTITY_ID_THAT_DOES_NOT_EXIST,
    ],
)
@pytest.mark.parametrize(
    "api_key",
    [ApiKey.ADMIN, ApiKey.SOME_USER, ApiKey.OWNER_USER],
    ids=["Administrator", "regular user", "possible owner"],
)
@pytest.mark.parametrize(
    "tag",
    ["OpenML100", "totally_new_tag_for_migration_testing"],
    ids=["typically existing tag", "new tag"],
)
async def test_task_tag_response_is_identical(
    task_id: Identifier,
    tag: str,
    api_key: str,
    py_api: httpx.AsyncClient,
    php_api: httpx.AsyncClient,
) -> None:
    await assert_tag_response_is_identical(
        identifier=task_id, tag=tag, api_key=api_key, entity="task", py_api=py_api, php_api=php_api
    )
