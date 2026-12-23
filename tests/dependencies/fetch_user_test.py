from contextlib import aclosing
from http import HTTPStatus
from typing import TYPE_CHECKING

import pytest

from core.errors import AuthenticationFailedError, AuthenticationRequiredError
from database.users import User
from routers.dependencies import API_KEY_HEADER_FIELD, fetch_user, fetch_user_or_raise
from tests.users import ADMIN_USER, OWNER_USER, SOME_USER, ApiKey

if TYPE_CHECKING:
    import httpx
    from sqlalchemy.ext.asyncio import AsyncSession


@pytest.mark.parametrize(
    ("api_key", "user"),
    [
        (ApiKey.ADMIN, ADMIN_USER),
        (ApiKey.OWNER_USER, OWNER_USER),
        (ApiKey.SOME_USER, SOME_USER),
    ],
)
async def test_fetch_user(api_key: str, user: User, userdb_session: AsyncSession) -> None:
    async with aclosing(fetch_user(api_key=api_key, user_data=userdb_session)) as agen:
        db_user = await anext(agen)
    assert isinstance(db_user, User)
    assert db_user.user_id == user.user_id
    assert set(await db_user.get_groups()) == set(await user.get_groups())


async def test_fetch_user_no_key_no_user() -> None:
    async with aclosing(fetch_user(api_key=None, user_data=None)) as agen:  # type: ignore[arg-type]
        assert await anext(agen) is None


async def test_fetch_user_invalid_key_raises(userdb_session: AsyncSession) -> None:
    with pytest.raises(AuthenticationFailedError):
        async with aclosing(fetch_user(api_key=ApiKey.INVALID, user_data=userdb_session)) as agen:
            await anext(agen)


async def test_fetch_user_invalid_key_format_raises(py_api: httpx.AsyncClient) -> None:
    # could use any endpoint that requires authentication
    response = await py_api.post(
        "/datasets/1/tags", json={"tag": "test"}, headers={API_KEY_HEADER_FIELD: "foo"}
    )
    assert response.status_code == HTTPStatus.UNPROCESSABLE_CONTENT
    assert response.json()["type"] == "https://openml.org/problems/validation-error"
    assert response.json()["errors"][0]["input"] == "foo"
    assert response.json()["errors"][0]["loc"] == ["header", API_KEY_HEADER_FIELD]


async def test_fetch_user_or_raise_raises_if_no_user() -> None:
    # This function calls `fetch_user` through dependency injection,
    # so it only needs to correctly handle possible output of `fetch_user`.
    with pytest.raises(AuthenticationRequiredError):
        fetch_user_or_raise(user=None)
