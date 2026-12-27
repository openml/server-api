import re
from datetime import UTC, datetime
from http import HTTPStatus
from typing import TYPE_CHECKING, Any

import pytest

from core.errors import StudyConflictError
from routers.dependencies import API_KEY_HEADER_FIELD
from tests.users import ApiKey

if TYPE_CHECKING:
    import httpx


@pytest.mark.mut
async def test_create_task_study(py_api: httpx.AsyncClient) -> None:
    response = await py_api.post(
        "/studies",
        json={
            "name": "Test Study",
            "alias": "test-study",
            "main_entity_type": "task",
            "description": "A test study",
            "tasks": [1, 2, 3],
            "runs": [],
        },
        headers={API_KEY_HEADER_FIELD: ApiKey.SOME_USER},
    )
    assert response.status_code == HTTPStatus.OK
    body = response.json()
    assert "study_id" in body
    study_id = body["study_id"]
    assert isinstance(study_id, int)

    study = await py_api.get(f"/studies/{study_id}")
    assert study.status_code == HTTPStatus.OK
    expected = {
        "id": study_id,
        "alias": "test-study",
        "main_entity_type": "task",
        "name": "Test Study",
        "description": "A test study",
        "visibility": "public",
        "status": "in_preparation",
        "creator": 2,
        "data_ids": [1, 1, 1],
        "task_ids": [1, 2, 3],
        "run_ids": [],
        "flow_ids": [],
        "setup_ids": [],
    }
    new_study = study.json()

    creation_date = datetime.fromisoformat(new_study.pop("creation_date"))
    assert creation_date.date() == datetime.now(UTC).date()
    assert new_study == expected


@pytest.mark.mut
@pytest.mark.parametrize(
    ("entities", "detail"),
    [
        ({"tasks": [80123]}, "One or more of the tasks do not exist."),
        ({"tasks": [1, 1]}, r"Task 1 is already attached to study \d+\."),
        ({"tasks": [2**40]}, "One specified ids is not in the valid range of task ids."),
        (
            {"main_entity_type": "run", "runs": [80123]},
            "One or more of the runs do not exist.",
        ),
        (
            {"main_entity_type": "run", "runs": [24, 24]},
            r"Run 24 is already attached to study \d+\.",
        ),
        (
            {"main_entity_type": "run", "runs": [2**40]},
            "One specified ids is not in the valid range of run ids.",
        ),
    ],
    ids=[
        "missing task",
        "duplicate task",
        "out of range task",
        "missing run",
        "duplicate run",
        "out of range run",
    ],
)
async def test_create_study_with_invalid_entities_raises(
    entities: dict[str, Any],
    detail: str,
    py_api: httpx.AsyncClient,
) -> None:
    response = await py_api.post(
        "/studies",
        json={"name": "Test Study", "description": "A test study", **entities},
        headers={API_KEY_HEADER_FIELD: ApiKey.SOME_USER},
    )
    assert response.status_code == HTTPStatus.CONFLICT, response.content
    assert response.headers["content-type"] == "application/problem+json"
    error = response.json()
    assert error["type"] == StudyConflictError.uri
    assert re.fullmatch(detail, error["detail"])
