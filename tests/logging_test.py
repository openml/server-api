import io
import string

import httpx
import hypothesis
import pytest
from fastapi import FastAPI
from hypothesis import given
from hypothesis import strategies as st
from loguru import logger

from core.logging import _mask_api_key, request_response_logger


@pytest.mark.parametrize(
    ("key", "masked_key"),
    [
        ("", ""),
        ("a", "*"),
        ("aa", "**"),
        ("aaa", "***"),
        ("aaaa", "****"),
        ("aaaaa", "****a"),
        ("a" * 32, "*" * 28 + "aaaa"),
        ("a" * 40, "*" * 36 + "aaaa"),
    ],
)
def test_mask_api_key(key: str, masked_key: str) -> None:
    assert _mask_api_key(key) == masked_key


@hypothesis.settings(  # type: ignore[untyped-decorator]  # 108
    max_examples=50,  # This number needs to be better motivated
    deadline=None,
)
@given(  # type: ignore[untyped-decorator]  # 108
    key=st.text(alphabet=string.hexdigits, min_size=1),
    min_characters_masked=st.integers(min_value=1),
    max_characters_shown=st.integers(min_value=0),
)
def test_mask_api_key_parameters(
    key: str, min_characters_masked: int, max_characters_shown: int
) -> None:
    masked_key = _mask_api_key(key, min_characters_masked, max_characters_shown)
    assert masked_key != key
    assert len(masked_key.lstrip("*")) <= max_characters_shown
    assert masked_key.count("*") >= min(len(key), min_characters_masked)


@pytest.mark.parametrize("min_mask", [-1, 0])
def test_mask_api_key_min_characters_masked_check(min_mask: int) -> None:
    with pytest.raises(ValueError, match="min_characters_masked"):
        _mask_api_key("foo", min_characters_masked=min_mask)


@pytest.mark.parametrize("max_shown", [-1])
def test_mask_api_key_max_characters_shown_check(max_shown: int) -> None:
    with pytest.raises(ValueError, match=r"max_characters_shown"):
        _mask_api_key("foo", max_characters_shown=max_shown)


async def test_request_logger_omits_api_key_from_url() -> None:
    app = FastAPI()
    app.middleware("http")(request_response_logger)
    log = io.StringIO()
    sink = logger.add(log, serialize=True)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        await client.get("/datasets/1?api_key=key-one&tag=foo&api_key=key-two")
    logger.remove(sink)

    assert '"url": "http://test/datasets/1?tag=foo"' in log.getvalue()
    assert '"query_params": "tag=foo"' in log.getvalue()
    assert "key-one" not in log.getvalue()
    assert "key-two" not in log.getvalue()
