"""CLI の安定 exit code taxonomy (原則 2)。

エージェントが exit code で失敗カテゴリを分岐できるよう、code↔意味のマッピングは
変えない (将来追加だけ)。新しい code は **必ず大きい番号を採番**。
"""
from __future__ import annotations

from lcsc.errors import (
    LcscAPIError,
    LcscError,
    LcscHTTPError,
    LcscInvalidField,
    LcscNotFound,
    LcscProductNotFound,
    LcscServerError,
    LcscWAFBlocked,
)

# 安定マッピング (decoded by agents; do not renumber)
EXIT_OK = 0
EXIT_GENERIC = 1
EXIT_USAGE = 2          # typer の usage エラー (typer 自身が使う)
EXIT_NOT_FOUND = 4      # LcscProductNotFound / LcscNotFound
EXIT_INVALID_FIELD = 22  # LcscInvalidField / ValueError
EXIT_WAF = 23            # LcscWAFBlocked
EXIT_SERVER = 24         # LcscServerError
EXIT_HTTP = 30           # その他 LcscHTTPError


def exit_code_for(exc: BaseException) -> int:
    """例外から exit code を決定。

    マッピングは原則 2 の安定 taxonomy。``LcscError`` の各派生 / ``ValueError`` /
    その他で異なる code を返す。
    """
    if isinstance(exc, LcscProductNotFound):
        return EXIT_NOT_FOUND
    if isinstance(exc, LcscNotFound):
        return EXIT_NOT_FOUND
    if isinstance(exc, LcscInvalidField):
        return EXIT_INVALID_FIELD
    if isinstance(exc, LcscWAFBlocked):
        return EXIT_WAF
    if isinstance(exc, LcscServerError):
        return EXIT_SERVER
    if isinstance(exc, LcscHTTPError):
        return EXIT_HTTP
    if isinstance(exc, LcscAPIError):
        return EXIT_GENERIC
    if isinstance(exc, ValueError):
        return EXIT_INVALID_FIELD
    return EXIT_GENERIC


# agent-context 用の説明テーブル
EXIT_CODE_TABLE: list[dict[str, object]] = [
    {"code": EXIT_OK,            "name": "ok",            "description": "Success."},
    {"code": EXIT_GENERIC,       "name": "generic",       "description": "Unclassified error."},
    {"code": EXIT_USAGE,         "name": "usage",         "description": "Bad CLI usage (typer)."},
    {"code": EXIT_NOT_FOUND,     "name": "not_found",     "description": "Resource not found (LcscProductNotFound, LcscNotFound)."},
    {"code": EXIT_INVALID_FIELD, "name": "invalid_field", "description": "Invalid input or filter (LcscInvalidField, ValueError)."},
    {"code": EXIT_WAF,           "name": "waf_blocked",   "description": "Request blocked by upstream WAF; sanitize input."},
    {"code": EXIT_SERVER,        "name": "server_error",  "description": "LCSC server-side error."},
    {"code": EXIT_HTTP,          "name": "http_error",    "description": "Transport / non-200 HTTP error."},
]
