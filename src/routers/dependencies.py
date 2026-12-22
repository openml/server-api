"""Common dependencies for router endpoints.

See also https://fastapi.tiangolo.com/reference/dependencies/
"""

from collections.abc import AsyncGenerator, AsyncIterator
from typing import Annotated

from fastapi import Depends
from fastapi.exceptions import RequestValidationError
from fastapi.security import APIKeyHeader
from loguru import logger
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from core.errors import AuthenticationFailedError, AuthenticationRequiredError
from database.engine import expdb_database, user_database
from database.users import User, is_valid_api_key_format

API_KEY_HEADER_FIELD = "X-API-Key"
api_key_scheme = APIKeyHeader(
    name=API_KEY_HEADER_FIELD,
    scheme_name="API Key",
    description="OpenML API key for the user account.",
    auto_error=False,
)


async def _expdb_session() -> AsyncIterator[AsyncSession]:
    engine = expdb_database()
    async with AsyncSession(engine) as session, session.begin():
        yield session


# FastAPI 0.118 made default dependencies request scoped, which means their clean
# up code is called *after* the response is sent. For database dependencies,
# this means that their data is committed only after the response is sent.
# While we could make all users of _expdb_session and _userdb_session require them
# to specify they are function scoped, since its default desired behavior we instead
# provide a wrapper in expdb_session and userdb_session which automates that for us.
async def expdb_session(
    session: Annotated[AsyncSession, Depends(_expdb_session, scope="function")],
) -> AsyncSession:
    return session


async def _userdb_session() -> AsyncIterator[AsyncSession]:
    engine = user_database()
    async with AsyncSession(engine) as session, session.begin():
        yield session


async def userdb_session(
    session: Annotated[AsyncSession, Depends(_userdb_session, scope="function")],
) -> AsyncSession:
    return session


async def fetch_user(
    api_key: Annotated[str | None, Depends(api_key_scheme)] = None,
    user_data: Annotated[AsyncSession | None, Depends(userdb_session)] = None,
) -> AsyncGenerator[User | None]:
    if not (api_key and user_data):
        yield None
        return

    if api_key is not None and not is_valid_api_key_format(api_key):
        raise RequestValidationError(
            errors=[
                {
                    "type": "string_pattern_mismatch",
                    "loc": ("header", API_KEY_HEADER_FIELD),
                    "msg": "Input should be a 32 character hexidecimal string.",
                    "input": api_key,
                },
            ],
        )

    user = await User.fetch(api_key, user_data)
    masked_key = api_key[-4:]
    if not user:
        logger.info("Authentication failed.", api_key=masked_key)
        msg = "Invalid API key provided."
        raise AuthenticationFailedError(msg)

    logger.info(
        "User {identifier} authenticated with api key ending in '{api_key}'.",
        identifier=user.user_id,
        api_key=masked_key,
    )
    with logger.contextualize(user_id=user.user_id):
        yield user


def fetch_user_or_raise(
    user: Annotated[User | None, Depends(fetch_user)] = None,
) -> User:
    if user is None:
        logger.info("Unauthenticated user tried to access endpoint that requires authentication.")
        msg = "No API key provided."
        raise AuthenticationRequiredError(msg)
    return user


LIMIT_DEFAULT = 100
LIMIT_MAX = 1000


class Pagination(BaseModel):
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=LIMIT_DEFAULT, gt=0, le=LIMIT_MAX)
