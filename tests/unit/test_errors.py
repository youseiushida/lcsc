"""``lcsc.errors`` のテスト。"""
from __future__ import annotations

import pytest

from lcsc import errors as e


def test_raise_200_is_noop():
    e.raise_from_response(200, None)
    e.raise_from_response(200, "ignored")


def test_raise_405_invalid_field():
    with pytest.raises(e.LcscInvalidField) as exc:
        e.raise_from_response(405, "Invalid field. Please check again.",
                              endpoint="/foo")
    assert exc.value.code == 405
    assert "Invalid field" in str(exc.value)
    assert exc.value.endpoint == "/foo"


def test_raise_405_product_not_exist():
    with pytest.raises(e.LcscProductNotFound):
        e.raise_from_response(405, "This product does not exist.")


def test_raise_404_not_found():
    with pytest.raises(e.LcscNotFound):
        e.raise_from_response(
            404, "The static resource is unavailable. Please refresh the page."
        )


def test_raise_500_server_error():
    with pytest.raises(e.LcscServerError):
        e.raise_from_response(500, "Invalid request param.")
    with pytest.raises(e.LcscServerError):
        e.raise_from_response(500, "Something went wrong on our end.")


def test_raise_unknown_code_falls_through():
    with pytest.raises(e.LcscAPIError) as exc:
        e.raise_from_response(999, "weird")
    assert exc.value.code == 999


def test_exception_hierarchy():
    # すべての API エラーは LcscError 派生
    assert issubclass(e.LcscAPIError, e.LcscError)
    assert issubclass(e.LcscHTTPError, e.LcscError)
    assert issubclass(e.LcscWAFBlocked, e.LcscHTTPError)
    assert issubclass(e.LcscInvalidField, e.LcscAPIError)
    assert issubclass(e.LcscProductNotFound, e.LcscAPIError)
    assert issubclass(e.LcscNotFound, e.LcscAPIError)
    assert issubclass(e.LcscServerError, e.LcscAPIError)


def test_http_error_carries_body():
    err = e.LcscHTTPError("oops", status_code=503, body="<html>...</html>")
    assert err.status_code == 503
    assert err.body == "<html>...</html>"
