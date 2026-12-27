"""Defines endpoints relating to studies."""

from typing import TYPE_CHECKING, Annotated, Literal

from fastapi import APIRouter, Body, Depends
from loguru import logger
from pydantic import BaseModel

import database.studies
from core.errors import (
    AuthenticationRequiredError,
    StudyAliasExistsError,
    StudyConflictError,
    StudyInvalidTypeError,
    StudyLegacyError,
    StudyNotEditableError,
    StudyNotFoundError,
    StudyPrivateError,
)
from core.formatting import str_to_bool
from core.types import Identifier
from database.models.base import UntypedRow
from database.users import User
from routers.dependencies import expdb_session, fetch_user, fetch_user_or_raise
from routers.schemas.core import Visibility
from routers.schemas.study import CreateStudy, Study, StudyStatus, StudyType

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/studies", tags=["studies"])


async def _get_study_raise_otherwise(
    id_or_alias: Identifier | str,
    user: User | None,
    expdb: AsyncSession,
) -> UntypedRow:
    search_by_id = isinstance(id_or_alias, int) or id_or_alias.isdigit()
    if search_by_id:
        study = await database.studies.get_by_id(int(id_or_alias), expdb)
    else:
        study = await database.studies.get_by_alias(str(id_or_alias), expdb)

    if study is None:
        search_type = "id" if search_by_id else "alias"
        msg = f"Study with {search_type} {id_or_alias} not found."
        raise StudyNotFoundError(msg)
    if study.visibility == Visibility.PRIVATE:
        if user is None:
            msg = "Must authenticate for private study."
            raise AuthenticationRequiredError(msg)
        if study.creator != user.user_id and not await user.is_admin():
            msg = "Study is private."
            raise StudyPrivateError(msg)
    if str_to_bool(study.legacy):
        msg = "Legacy studies are no longer supported."
        raise StudyLegacyError(msg)
    return study


class AttachDetachResponse(BaseModel):
    """Response format for attaching or detaching an entity from a study."""

    study_id: Identifier
    main_entity_type: StudyType


@router.post("/attach")
async def attach_to_study(
    study_id: Annotated[Identifier, Body()],
    entity_ids: Annotated[list[Identifier], Body()],
    user: Annotated[User, Depends(fetch_user_or_raise)],
    expdb: Annotated[AsyncSession, Depends(expdb_session)],
) -> AttachDetachResponse:
    """Add runs or tasks to a study which is in preparation."""
    if user is None:
        msg = "Authentication required."
        raise AuthenticationRequiredError(msg)
    study = await _get_study_raise_otherwise(study_id, user, expdb)
    # PHP lets *anyone* edit *any* study. We're not going to do that.
    if study.creator != user.user_id and not await user.is_admin():
        msg = f"Study {study_id} can only be edited by its creator."
        logger.warning(
            "User {user_id} attempted to attach entities to study they do not own.",
            study_id=study_id,
            entity_ids=entity_ids,
            user_id=user.user_id,
        )
        raise StudyNotEditableError(msg)
    if study.status != StudyStatus.IN_PREPARATION:
        msg = f"Study {study_id} can only be edited while in preparation."
        raise StudyNotEditableError(msg)

    # We let the database handle the constraints on whether
    # the entity is already attached or if it even exists.
    try:
        if study.type_ == StudyType.TASK:
            await database.studies.attach_tasks(
                task_ids=entity_ids,
                study_id=study_id,
                user=user,
                session=expdb,
            )
        else:
            await database.studies.attach_runs(
                run_ids=entity_ids,
                study_id=study_id,
                user=user,
                session=expdb,
            )
    except ValueError as e:
        msg = str(e)
        raise StudyConflictError(msg) from e
    logger.info(
        "User {user_id} attached entities to study {study_id}.",
        study_id=study_id,
        entity_ids=entity_ids,
        user_id=user.user_id,
    )
    return AttachDetachResponse(study_id=study_id, main_entity_type=study.type_)


@router.post("/")
async def create_study(
    study: CreateStudy,
    user: Annotated[User, Depends(fetch_user_or_raise)],
    expdb: Annotated[AsyncSession, Depends(expdb_session)],
) -> dict[Literal["study_id"], int]:
    """Create a new study."""
    if study.main_entity_type == StudyType.RUN and study.tasks:
        msg = "Cannot create a run study with tasks."
        raise StudyInvalidTypeError(msg)
    if study.main_entity_type == StudyType.TASK and study.runs:
        msg = "Cannot create a task study with runs."
        raise StudyInvalidTypeError(msg)
    if study.alias and await database.studies.get_by_alias(study.alias, expdb):
        msg = f"Study alias {study.alias} already exists."
        raise StudyAliasExistsError(msg)
    study_id = await database.studies.create(study, user, expdb)
    # As with attaching, we let the database handle the constraints on whether
    # the entities exist and are listed only once.
    try:
        if study.main_entity_type == StudyType.TASK:
            for task_id in study.tasks:
                await database.studies.attach_task(task_id, study_id, user, expdb)
        if study.main_entity_type == StudyType.RUN:
            for run_id in study.runs:
                await database.studies.attach_run(
                    run_id=run_id,
                    study_id=study_id,
                    user=user,
                    expdb=expdb,
                )
    except ValueError as e:
        raise StudyConflictError(str(e)) from e
    logger.info(
        "User {user_id} created study {study_id}.",
        study_id=study_id,
        user_id=user.user_id,
    )
    # Make sure that invalid fields raise an error (e.g., "task_ids")
    return {"study_id": study_id}


@router.get("/{alias_or_id}")
async def get_study(
    alias_or_id: Identifier | str,
    expdb: Annotated[AsyncSession, Depends(expdb_session)],
    user: Annotated[User | None, Depends(fetch_user)] = None,
) -> Study:
    """Get a study by id or alias."""
    study = await _get_study_raise_otherwise(alias_or_id, user, expdb)
    study_data = await database.studies.get_study_data(study, expdb)
    return Study(
        _legacy=str_to_bool(study.legacy),
        id=study.id,
        name=study.name,
        alias=study.alias,
        main_entity_type=study.type_,
        description=study.description,
        visibility=study.visibility,
        status=study.status,
        creation_date=study.creation_date,
        uploader_id=study.creator,
        data_ids=[row.data_id for row in study_data],
        task_ids=[row.task_id for row in study_data],
        run_ids=[row.run_id for row in study_data] if study.type_ == StudyType.RUN else [],
        flow_ids=[row.flow_id for row in study_data] if study.type_ == StudyType.RUN else [],
        setup_ids=[row.setup_id for row in study_data] if study.type_ == StudyType.RUN else [],
    )
