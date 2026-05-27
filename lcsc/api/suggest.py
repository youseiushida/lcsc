"""``/ftps/wm/search/v2/pre`` (推奨) と ``/ftps/wm/search/pre`` (v1, レガシー) のラッパー。"""
from __future__ import annotations

from typing import TYPE_CHECKING

from ..models import SuggestGroup

if TYPE_CHECKING:
    from ..client import LcscClient


class SuggestAPI:
    """サジェスト (オートコンプリート)。"""

    def __init__(self, client: "LcscClient") -> None:
        self._c = client

    def __call__(self, keyword: str) -> list[SuggestGroup]:
        """v2 サジェストの便宜エイリアス。"""
        return self.v2(keyword)

    def v2(self, keyword: str) -> list[SuggestGroup]:
        """v2 サジェスト。タイプ別グループのリストを返す。

        空文字や ``None``、空白のみは ``LcscInvalidField`` を投げる (Section 3 参照)。
        """
        result = self._c.get_json(
            "/ftps/wm/search/v2/pre", params={"keyword": keyword}
        )
        if not result:
            return []
        return [SuggestGroup.model_validate(g) for g in result]

    def v1(self, keyword: str) -> dict[str, list[str]]:
        """v1 サジェスト (レガシー)。``{"Category": [...], "MPN": [...], ...}`` を返す。"""
        result = self._c.get_json(
            "/ftps/wm/search/pre", params={"keyword": keyword}
        )
        return result or {}
