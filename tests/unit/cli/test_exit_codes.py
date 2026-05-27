"""``lcsc.cli.exit_codes`` — エラー → exit code マッピングの安定性。"""
from __future__ import annotations

import pytest

from lcsc import (
    LcscAPIError,
    LcscHTTPError,
    LcscInvalidField,
    LcscNotFound,
    LcscProductNotFound,
    LcscServerError,
    LcscWAFBlocked,
)
from lcsc.cli.exit_codes import (
    EXIT_CODE_TABLE,
    EXIT_GENERIC,
    EXIT_HTTP,
    EXIT_INVALID_FIELD,
    EXIT_NOT_FOUND,
    EXIT_OK,
    EXIT_SERVER,
    EXIT_WAF,
    exit_code_for,
)


@pytest.mark.parametrize("exc, expected", [
    (LcscProductNotFound(405, "x"), EXIT_NOT_FOUND),
    (LcscNotFound(404, "x"), EXIT_NOT_FOUND),
    (LcscInvalidField(405, "x"), EXIT_INVALID_FIELD),
    (LcscWAFBlocked("blocked", status_code=403), EXIT_WAF),
    (LcscServerError(500, "x"), EXIT_SERVER),
    (LcscHTTPError("oops"), EXIT_HTTP),
    (LcscAPIError(999, "x"), EXIT_GENERIC),
    (ValueError("bad input"), EXIT_INVALID_FIELD),
    (RuntimeError("?"), EXIT_GENERIC),
])
def test_exit_code_mapping(exc, expected):
    assert exit_code_for(exc) == expected


def test_exit_code_table_is_complete():
    codes_in_table = {row["code"] for row in EXIT_CODE_TABLE}
    expected = {EXIT_OK, EXIT_GENERIC, 2,  # EXIT_USAGE
                EXIT_NOT_FOUND, EXIT_INVALID_FIELD,
                EXIT_WAF, EXIT_SERVER, EXIT_HTTP}
    assert codes_in_table == expected


def test_exit_code_table_rows_are_documented():
    for row in EXIT_CODE_TABLE:
        assert row["name"], f"missing name on {row}"
        assert row["description"], f"missing description on {row}"
