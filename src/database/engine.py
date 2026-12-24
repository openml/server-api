"""Functions relating to the database engines."""

import functools

from loguru import logger
from sqlalchemy.engine import URL
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from config import DatabaseConfiguration, get_config


def _create_engine(db_config: DatabaseConfiguration) -> AsyncEngine:
    db_url = URL.create(
        drivername=db_config.drivername,
        username=db_config.username,
        password=db_config.password,
        host=db_config.host,
        port=db_config.port,
        database=db_config.database,
    )

    logger.info("Creating database engine for {db_url}", db_url=db_url)
    return create_async_engine(
        db_url,
        echo=db_config.echo,
        pool_recycle=3600,
        # Keep query parameters, such as API keys, out of error messages and logs.
        hide_parameters=True,
    )


@functools.cache
def user_database() -> AsyncEngine:
    """Get a database engine connected to the `openml` database."""
    return _create_engine(get_config().openml_database)


@functools.cache
def expdb_database() -> AsyncEngine:
    """Get a database engine connected to the `openml_expdb` database."""
    return _create_engine(get_config().expdb_database)


async def close_databases() -> None:
    """Close all database connections."""
    for db in (user_database, expdb_database):
        if db.cache_info().currsize == 1:
            engine = db()
            logger.info("Disposing of engine connected to {db_url}", db_url=engine.url)
            try:
                await engine.dispose()
            except Exception:  # noqa: BLE001
                logger.exception(
                    "Issue disposing of database engine for {db_url}",
                    db_url=engine.url,
                )
            db.cache_clear()
