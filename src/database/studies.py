import re
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Literal, cast

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from core.types import Identifier
from database.models.base import UntypedRow
from database.users import User
from routers.schemas.study import CreateStudy, StudyType

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession


async def get_by_id(study_id: Identifier, connection: AsyncSession) -> UntypedRow | None:
    row = await connection.execute(
        text(
            """
            SELECT *, main_entity_type as type_
            FROM study
            WHERE id = :study_id
            """,
        ),
        params={"study_id": study_id},
    )
    return row.one_or_none()


async def get_by_alias(alias: str, connection: AsyncSession) -> UntypedRow | None:
    row = await connection.execute(
        text(
            """
            SELECT *, main_entity_type as type_
            FROM study
            WHERE alias = :study_id
            """,
        ),
        params={"study_id": alias},
    )
    return row.one_or_none()


async def get_study_data(study: UntypedRow, expdb: AsyncSession) -> Sequence[UntypedRow]:
    """Return data related to the study, content depends on the study type.

    For task studies: (task id, dataset id)
    For run studies: (run id, task id, setup id, dataset id, flow id)
    """
    if study.type_ == StudyType.TASK:
        rows = await expdb.execute(
            text(
                """
                SELECT ts.task_id as task_id, ti.value as data_id
                FROM task_study as ts LEFT JOIN task_inputs ti ON ts.task_id = ti.task_id
                WHERE ts.study_id = :study_id AND ti.input = 'source_data'
                """,
            ),
            params={"study_id": study.id},
        )
        return rows.all()

    rows = await expdb.execute(
        text(
            """
            SELECT
                rs.run_id as run_id,
                run.task_id as task_id,
                run.setup as setup_id,
                ti.value as data_id,
                setup.implementation_id as flow_id
            FROM run_study as rs
            JOIN run ON run.rid = rs.run_id
            JOIN algorithm_setup as setup ON setup.sid = run.setup
            JOIN task_inputs as ti ON ti.task_id = run.task_id
            WHERE rs.study_id = :study_id AND ti.input = 'source_data'
            """,
        ),
        params={"study_id": study.id},
    )
    return rows.all()


async def create(study: CreateStudy, user: User, expdb: AsyncSession) -> int:
    await expdb.execute(
        text(
            """
            INSERT INTO study (
                name, alias, benchmark_suite, main_entity_type, description,
                creator, legacy, creation_date
            )
            VALUES (
                :name, :alias, :benchmark_suite, :main_entity_type, :description,
                 :creator, 'n', :creation_date
            )
            """,
        ),
        params={
            "name": study.name,
            "alias": study.alias,
            "main_entity_type": study.main_entity_type,
            "description": study.description,
            "creator": user.user_id,
            "creation_date": datetime.now(UTC),
            "benchmark_suite": study.benchmark_suite,
        },
    )
    row = await expdb.execute(text("""SELECT LAST_INSERT_ID();"""))
    (study_id,) = row.one()
    return cast("int", study_id)


def _describe_link_error(error: Exception, entity: Literal["task", "run"]) -> str | None:
    """Describe why the `entity` could not be linked to a study, or None if it is unknown."""
    msg = str(error)
    if match := re.search(rf"Duplicate entry '(\d+)-(\d+)' for key '{entity}_study.PRIMARY'", msg):
        name = entity.capitalize()
        return f"{name} {match.group(2)} is already attached to study {match.group(1)}."
    if "a foreign key constraint fails" in msg:
        # The message and exception have no information about which entity is invalid.
        return f"One or more of the {entity}s do not exist."
    if f"Out of range value for column '{entity}_id'" in msg:
        return f"One specified ids is not in the valid range of {entity} ids."
    return None


async def attach_task(
    task_id: Identifier,
    study_id: Identifier,
    user: User,
    expdb: AsyncSession,
) -> None:
    try:
        await expdb.execute(
            text(
                """
                INSERT INTO task_study (study_id, task_id, uploader)
                VALUES (:study_id, :task_id, :user_id)
                """,
            ),
            params={"study_id": study_id, "task_id": task_id, "user_id": user.user_id},
        )
    except DBAPIError as e:
        if msg := _describe_link_error(e, "task"):
            raise ValueError(msg) from e
        raise


async def attach_run(
    *,
    run_id: Identifier,
    study_id: Identifier,
    user: User,
    expdb: AsyncSession,
) -> None:
    try:
        await expdb.execute(
            text(
                """
                INSERT INTO run_study (study_id, run_id, uploader)
                VALUES (:study_id, :run_id, :user_id)
                """,
            ),
            params={"study_id": study_id, "run_id": run_id, "user_id": user.user_id},
        )
    except DBAPIError as e:
        if msg := _describe_link_error(e, "run"):
            raise ValueError(msg) from e
        raise


async def attach_tasks(
    *,
    study_id: Identifier,
    task_ids: list[Identifier],
    user: User,
    session: AsyncSession,
) -> None:
    to_link = [(study_id, task_id, user.user_id) for task_id in task_ids]
    try:
        await session.execute(
            text(
                """
                INSERT INTO task_study (study_id, task_id, uploader)
                VALUES (:study_id, :task_id, :user_id)
                """,
            ),
            params=[{"study_id": s, "task_id": t, "user_id": u} for s, t, u in to_link],
        )
    except DBAPIError as e:
        if msg := _describe_link_error(e, "task"):
            raise ValueError(msg) from e
        raise


async def attach_runs(
    study_id: Identifier,
    run_ids: list[Identifier],
    user: User,
    session: AsyncSession,
) -> None:
    raise NotImplementedError
