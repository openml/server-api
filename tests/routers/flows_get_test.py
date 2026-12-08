import asyncio
from http import HTTPStatus
from typing import TYPE_CHECKING, Any

import deepdiff.diff
import pytest
from sqlalchemy import text

from core.conversions import (
    nested_remove_single_element_list,
    nested_str_to_num,
)
from core.types import Identifier

if TYPE_CHECKING:
    import httpx
    from sqlalchemy.ext.asyncio import AsyncSession

    from tests.conftest import Flow


async def test_get_flow_no_subflow(py_api: httpx.AsyncClient) -> None:
    response = await py_api.get("/flows/1")
    assert response.status_code == HTTPStatus.OK
    expected = {
        "id": 1,
        "uploader": 16,
        "name": "weka.ZeroR",
        "custom_name": None,
        "class_name": "weka.classifiers.rules.ZeroR",
        "version": 1,
        "external_version": "Weka_3.9.0_12024",
        "description": "Weka implementation of ZeroR",
        "upload_date": "2017-03-24T14:26:38",
        "language": "English",
        "dependencies": "Weka_3.9.0",
        "parameter": [
            {
                "name": "-do-not-check-capabilities",
                "data_type": "flag",
                "default_value": None,
                "description": "If set, classifier capabilities are not checked before classifier is built\n\t(use with caution).",  # noqa: E501
            },
            {
                "name": "batch-size",
                "data_type": "option",
                "default_value": None,
                "description": "The desired batch size for batch prediction  (default 100).",
            },
            {
                "name": "num-decimal-places",
                "data_type": "option",
                "default_value": None,
                "description": "The number of decimal places for the output of numbers in the model (default 2).",  # noqa: E501
            },
            {
                "name": "output-debug-info",
                "data_type": "flag",
                "default_value": None,
                "description": "If set, classifier is run in debug mode and\n\tmay output additional info to the console",  # noqa: E501
            },
        ],
        "subflows": [],
        "tag": ["OpenmlWeka", "weka"],
    }
    difference = deepdiff.diff.DeepDiff(response.json(), expected, ignore_order=True)
    assert not difference


async def test_get_flow_with_subflow(py_api: httpx.AsyncClient) -> None:
    response = await py_api.get("/flows/3")
    assert response.status_code == HTTPStatus.OK
    expected = {
        "id": 3,
        "uploader": 16,
        "name": "weka.JRip",
        "custom_name": None,
        "class_name": "weka.classifiers.rules.JRip",
        "version": 1,
        "external_version": "Weka_3.9.0_10153",
        "description": (
            "William W. Cohen: Fast Effective Rule Induction. "
            "In: Twelfth International Conference on Machine Learning, 115-123, 1995."
        ),
        "upload_date": "2017-03-24T14:26:40",
        "language": "English",
        "dependencies": "Weka_3.9.0",
        "parameter": [
            {
                "name": "-do-not-check-capabilities",
                "data_type": "flag",
                "default_value": None,
                "description": (
                    "If set, classifier capabilities are not checked before classifier is built\n\t"
                    "(use with caution)."
                ),
            },
            {
                "name": "D",
                "data_type": "flag",
                "default_value": None,
                "description": "Set whether turn on the\n\tdebug mode (Default: false)",
            },
            {
                "name": "E",
                "data_type": "flag",
                "default_value": None,
                "description": (
                    "Whether NOT check the error rate>=0.5\n\t"
                    "in stopping criteria \t(default: check)"
                ),
            },
            {
                "name": "F",
                "data_type": "option",
                "default_value": 3,
                "description": (
                    "Set number of folds for REP\n\tOne fold is used as pruning set.\n\t(default 3)"
                ),
            },
            {
                "name": "N",
                "data_type": "option",
                "default_value": 2.0,
                "description": (
                    "Set the minimal weights of instances\n\twithin a split.\n\t(default 2.0)"
                ),
            },
            {
                "name": "O",
                "data_type": "option",
                "default_value": 2,
                "description": "Set the number of runs of\n\toptimizations. (Default: 2)",
            },
            {
                "name": "P",
                "data_type": "flag",
                "default_value": None,
                "description": "Whether NOT use pruning\n\t(default: use pruning)",
            },
            {
                "name": "S",
                "data_type": "option",
                "default_value": 1,
                "description": "The seed of randomization\n\t(Default: 1)",
            },
            {
                "name": "batch-size",
                "data_type": "option",
                "default_value": None,
                "description": "The desired batch size for batch prediction  (default 100).",
            },
            {
                "name": "num-decimal-places",
                "data_type": "option",
                "default_value": None,
                "description": (
                    "The number of decimal places for the output of numbers in "
                    "the model (default 2)."
                ),
            },
            {
                "name": "output-debug-info",
                "data_type": "flag",
                "default_value": None,
                "description": (
                    "If set, classifier is run in debug mode and\n\t"
                    "may output additional info to the console"
                ),
            },
        ],
        "subflows": [
            {
                "identifier": None,
                "flow": {
                    "id": 4,
                    "uploader": 16,
                    "name": "weka.J48",
                    "custom_name": None,
                    "class_name": "weka.classifiers.trees.J48",
                    "version": 1,
                    "external_version": "Weka_3.9.0_11194",
                    "description": (
                        "Ross Quinlan (1993). C4.5: Programs for Machine Learning. "
                        "Morgan Kaufmann Publishers, San Mateo, CA."
                    ),
                    "upload_date": "2017-03-24T14:26:40",
                    "language": "English",
                    "dependencies": "Weka_3.9.0",
                    "parameter": [
                        {
                            "name": "-do-not-check-capabilities",
                            "data_type": "flag",
                            "default_value": None,
                            "description": (
                                "If set, classifier capabilities are not checked"
                                " before classifier is built\n\t(use with caution)."
                            ),
                        },
                        {
                            "name": "-doNotMakeSplitPointActualValue",
                            "data_type": "flag",
                            "default_value": None,
                            "description": "Do not make split point actual value.",
                        },
                        {
                            "name": "A",
                            "data_type": "flag",
                            "default_value": None,
                            "description": "Laplace smoothing for predicted probabilities.",
                        },
                        {
                            "name": "B",
                            "data_type": "flag",
                            "default_value": None,
                            "description": "Use binary splits only.",
                        },
                        {
                            "name": "C",
                            "data_type": "option",
                            "default_value": 0.25,
                            "description": (
                                "Set confidence threshold for pruning.\n\t(default 0.25)"
                            ),
                        },
                        {
                            "name": "J",
                            "data_type": "flag",
                            "default_value": None,
                            "description": (
                                "Do not use MDL correction for info gain on numeric attributes."
                            ),
                        },
                        {
                            "name": "L",
                            "data_type": "flag",
                            "default_value": None,
                            "description": "Do not clean up after the tree has been built.",
                        },
                        {
                            "name": "M",
                            "data_type": "option",
                            "default_value": 2,
                            "description": (
                                "Set minimum number of instances per leaf.\n\t(default 2)"
                            ),
                        },
                        {
                            "name": "N",
                            "data_type": "option",
                            "default_value": None,
                            "description": (
                                "Set number of folds for reduced error\n\t"
                                "pruning. One fold is used as pruning set.\n\t(default 3)"
                            ),
                        },
                        {
                            "name": "O",
                            "data_type": "flag",
                            "default_value": None,
                            "description": "Do not collapse tree.",
                        },
                        {
                            "name": "Q",
                            "data_type": "option",
                            "default_value": None,
                            "description": "Seed for random data shuffling (default 1).",
                        },
                        {
                            "name": "R",
                            "data_type": "flag",
                            "default_value": None,
                            "description": "Use reduced error pruning.",
                        },
                        {
                            "name": "S",
                            "data_type": "flag",
                            "default_value": None,
                            "description": "Do not perform subtree raising.",
                        },
                        {
                            "name": "U",
                            "data_type": "flag",
                            "default_value": None,
                            "description": "Use unpruned tree.",
                        },
                        {
                            "name": "batch-size",
                            "data_type": "option",
                            "default_value": None,
                            "description": (
                                "The desired batch size for batch prediction  (default 100)."
                            ),
                        },
                        {
                            "name": "num-decimal-places",
                            "data_type": "option",
                            "default_value": None,
                            "description": (
                                "The number of decimal places for the output of numbers"
                                " in the model (default 2)."
                            ),
                        },
                        {
                            "name": "output-debug-info",
                            "data_type": "flag",
                            "default_value": None,
                            "description": (
                                "If set, classifier is run in debug mode and\n\t"
                                "may output additional info to the console"
                            ),
                        },
                    ],
                    "tag": ["OpenmlWeka", "weka"],
                    "subflows": [],
                },
            }
        ],
        "tag": ["OpenmlWeka", "weka"],
    }
    difference = deepdiff.diff.DeepDiff(response.json(), expected, ignore_order=True)
    assert not difference


async def test_private_flow_is_hidden_from_anonymous_requests(
    py_api: httpx.AsyncClient,
    expdb_session: AsyncSession,
    flow: Flow,
) -> None:
    await expdb_session.execute(
        text(
            "UPDATE implementation SET visibility = 'private', custom_name = 'hidden' "
            "WHERE id = :id"
        ),
        {"id": flow.id},
    )
    response = await py_api.get(f"/flows/{flow.id}")
    assert response.status_code == HTTPStatus.NOT_FOUND
    response = await py_api.get(f"/flows/exists/{flow.name}/{flow.external_version}")
    assert response.status_code == HTTPStatus.NOT_FOUND


async def test_get_flow_with_missing_parameter_metadata(py_api: httpx.AsyncClient) -> None:
    # Parameter `criterion` of flow 22 has no data type or description in the database.
    response = await py_api.get("/flows/22")
    assert response.status_code == HTTPStatus.OK
    flow = response.json()
    assert flow["custom_name"] == "sklearn.DecisionTreeClassifier"
    criterion = next(p for p in flow["parameter"] if p["name"] == "criterion")
    assert criterion["data_type"] is None
    assert criterion["description"] is None


async def test_get_flow_with_subflow_with_missing_parameter_metadata(
    py_api: httpx.AsyncClient,
) -> None:
    # Flow 19 has flow 22 as a subflow.
    response = await py_api.get("/flows/19")
    assert response.status_code == HTTPStatus.OK
    subflow_ids = {subflow["flow"]["id"] for subflow in response.json()["subflows"]}
    assert subflow_ids == {20, 21, 22}


# -- migration test --


def _convert_to_php_style(flow: dict[str, Any]) -> dict[str, Any]:
    """Convert a flow from the Python API to how the PHP API formats it."""
    # PHP uses [] instead of None for parameter fields and subflow identifiers.
    for parameter in flow["parameter"]:
        for field in ("default_value", "data_type", "description"):
            if parameter[field] is None:
                parameter[field] = []
    for subflow in flow["subflows"]:
        subflow["flow"] = _convert_to_php_style(subflow["flow"])
        if subflow["identifier"] is None:
            subflow["identifier"] = []
    # PHP omits empty fields, and calls subflows "component".
    flow["component"] = flow.pop("subflows")
    return {key: value for key, value in flow.items() if value not in (None, [])}


# Flows 110 and 206 do not exist in the test database.
@pytest.mark.parametrize(
    "flow_id",
    sorted(set(range(1, 374)) - {110, 206}),
)
async def test_get_flow_equal(
    flow_id: Identifier, py_api: httpx.AsyncClient, php_api: httpx.AsyncClient
) -> None:
    py_response, php_response = await asyncio.gather(
        py_api.get(f"/flows/{flow_id}"),
        php_api.get(f"/flow/{flow_id}"),
    )
    assert py_response.status_code == HTTPStatus.OK

    py_json = _convert_to_php_style(py_response.json())
    py_json = nested_remove_single_element_list(py_json)

    php_json = php_response.json()["flow"]
    # The reason we don't transform py_json to str is that it becomes harder to ignore numeric type
    # differences (e.g., '1.0' vs '1')
    php_json = nested_str_to_num(php_json)
    difference = deepdiff.diff.DeepDiff(
        py_json,
        php_json,
        ignore_order=True,
        ignore_numeric_type_changes=True,
    )
    assert not difference
