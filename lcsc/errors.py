"""LCSC ライブラリの例外クラス階層。

LCSC API はすべての成功/失敗を HTTP 200 + ボディの `code` で表現する (Section 11 参照)。
このモジュールはそのコードを Python の例外に変換する。

例外階層:

    LcscError                       # 基底
    ├── LcscHTTPError               # 接続失敗 / WAF 403 等の HTTP レベル異常
    │   └── LcscWAFBlocked          # WAF (Nginx 403) によるブロック
    └── LcscAPIError                # API ボディが ok=False のエラー全般
        ├── LcscInvalidField        # code=405 "Invalid field..." / "Product search error."
        ├── LcscNotFound            # code=404 "static resource is unavailable"
        ├── LcscProductNotFound     # code=405 "This product does not exist."
        └── LcscServerError         # code=500 内部エラー
"""
from __future__ import annotations


class LcscError(Exception):
    """LCSC ライブラリのすべての例外の基底。"""


class LcscHTTPError(LcscError):
    """HTTP レベルの異常 (非 200, タイムアウト, 接続拒否など)。"""

    def __init__(self, message: str, *, status_code: int | None = None,
                 body: str | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.body = body


class LcscWAFBlocked(LcscHTTPError):
    """LCSC の WAF (Nginx 403) でブロックされた。

    特殊文字 (``<script>``, ``' OR '1=1`` など) を含む入力を渡すと発生する。
    ライブラリは ``lcsc.utils.sanitize`` で入力を整形してから API に渡すべき。
    """


class LcscAPIError(LcscError):
    """API の応答ボディが ``ok=False`` のすべてのエラー。"""

    def __init__(self, code: int, msg: str | None,
                 *, endpoint: str | None = None) -> None:
        super().__init__(f"[{code}] {msg} (endpoint={endpoint})")
        self.code = code
        self.msg = msg
        self.endpoint = endpoint


class LcscInvalidField(LcscAPIError):
    """``code=405`` "Invalid field. Please check again." / "Product search error."

    リクエスト本文の必須フィールド欠如、フィールドの型不正など。
    例: ``globalKeyword`` を ``catalogIdList`` 無しで送信、``pageSize > 100`` など。
    """


class LcscNotFound(LcscAPIError):
    """``code=404`` "The static resource is unavailable. Please refresh the page."

    パス不正 (例: ``/product/brand/detail/`` に brand id が無い) のときに発生。
    """


class LcscProductNotFound(LcscAPIError):
    """``code=405`` "This product does not exist."

    存在しない / 廃番の productCode や productId を渡したとき。
    """


class LcscServerError(LcscAPIError):
    """``code=500`` の内部エラー。

    型エラー ("Invalid request param.") や、認証必要 API への匿名アクセス時に出る
    "Something went wrong on our end..." も含む。
    """


# --- ヘルパ: API レスポンスからの例外マッピング ----------------------------------

_NOT_FOUND_HINT = "does not exist"


def raise_from_response(code: int, msg: str | None,
                        *, endpoint: str | None = None) -> None:
    """API レスポンスの ``code`` / ``msg`` を Python 例外に変換する。

    ``code == 200`` のときは何もしない。

    :raises LcscProductNotFound: ``code=405`` かつ msg に "does not exist" を含む
    :raises LcscInvalidField:    ``code=405``
    :raises LcscNotFound:        ``code=404``
    :raises LcscServerError:     ``code=500``
    :raises LcscAPIError:        その他の非 200 コード
    """
    if code == 200:
        return
    msg_str = msg or ""
    if code == 405 and _NOT_FOUND_HINT in msg_str.lower():
        raise LcscProductNotFound(code, msg, endpoint=endpoint)
    if code == 405:
        raise LcscInvalidField(code, msg, endpoint=endpoint)
    if code == 404:
        raise LcscNotFound(code, msg, endpoint=endpoint)
    if code == 500:
        raise LcscServerError(code, msg, endpoint=endpoint)
    raise LcscAPIError(code, msg, endpoint=endpoint)
