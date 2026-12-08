"""Defines endpoints relating to Flows."""

from typing import TYPE_CHECKING, Annotated, Literal

from fastapi import APIRouter, Depends

import database.flows
from core.conversions import str_to_num
from core.errors import FlowNotFoundError
from core.types import Identifier
from database.users import User
from routers.dependencies import expdb_session, fetch_user
from routers.schemas.flows import Flow, Parameter, Subflow

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/flows", tags=["flows"])


def _can_read_flow(visibility: str, uploader: Identifier | None, user: User | None) -> bool:
    return visibility == "public" or (user is not None and user.user_id == uploader)


@router.get("/exists/{name}/{external_version}")
async def flow_exists(
    name: str,
    external_version: str,
    expdb: Annotated[AsyncSession, Depends(expdb_session)],
    user: Annotated[User | None, Depends(fetch_user)] = None,
) -> dict[Literal["flow_id"], int]:
    """Check if a Flow with the name and version exists, if so, return the flow id."""
    flow = await database.flows.get_by_name(
        name=name,
        external_version=external_version,
        expdb=expdb,
    )
    if flow is None or not _can_read_flow(flow.visibility, flow.uploader, user):
        msg = f"Flow with name {name} and external version {external_version} not found."
        raise FlowNotFoundError(msg)
    return {"flow_id": flow.id}


@router.get("/{flow_id}")
async def get_flow(
    flow_id: Identifier,
    expdb: Annotated[AsyncSession, Depends(expdb_session)],
    user: Annotated[User | None, Depends(fetch_user)] = None,
) -> Flow:
    """Get a Flow by its identifier."""
    flow = await database.flows.get(flow_id, expdb)
    if flow is None or not _can_read_flow(flow.visibility, flow.uploader, user):
        msg = f"Flow with id {flow_id} not found."
        raise FlowNotFoundError(msg)

    parameter_rows = await database.flows.get_parameters(flow_id, expdb)
    tags = await database.flows.get_tags(flow_id, expdb)
    subflow_rows = await database.flows.get_subflows(flow_id, expdb)
    parameters = [
        Parameter(
            name=parameter.name,
            # PHP sets the default value to [], not sure where that comes from.
            # In the modern interface, `None` is used instead for now, but I think it might
            # make more sense to omit it if there is none.
            default_value=str_to_num(parameter.default_value) if parameter.default_value else None,
            data_type=parameter.data_type,
            description=parameter.description,
        )
        for parameter in parameter_rows
    ]
    subflows = []
    for subflow in subflow_rows:
        subflows.append(  # noqa: PERF401
            Subflow(
                identifier=subflow.identifier,
                flow=await get_flow(flow_id=subflow.child_id, expdb=expdb, user=user),
            ),
        )

    return Flow(
        id=flow.id,
        uploader_id=flow.uploader,
        name=flow.name,
        custom_name=flow.custom_name,
        class_name=flow.class_name,
        version=flow.version,
        external_version=flow.external_version,
        description=flow.description,
        upload_date=flow.upload_date,
        language=flow.language,
        dependencies=flow.dependencies,
        parameter=parameters,
        subflows=subflows,
        tag=tags,
    )
