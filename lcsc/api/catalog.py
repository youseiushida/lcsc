"""カテゴリツリー関連 API。

エンドポイント:
- ``GET /ftps/wm/home/category`` — ホーム表示用 16 トップ
- ``GET /ftps/wm/product/category/tree`` — 全 40 トップマスター
- ``GET /ftps/wm/product/category/all/parent/level`` — パンくず
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from ..models import Category, CategoryNode

if TYPE_CHECKING:
    from ..client import LcscClient


class CatalogAPI:
    def __init__(self, client: "LcscClient") -> None:
        self._c = client

    def home_tree(self) -> list[CategoryNode]:
        """ホーム表示用カテゴリツリー (16 トップ)。"""
        result = self._c.get_json("/ftps/wm/home/category")
        return [CategoryNode.model_validate(n) for n in (result or [])]

    def master_tree(self) -> list[Category]:
        """全マスターカテゴリツリー (40 トップ、Office Supplies 等を含む)。"""
        result = self._c.get_json("/ftps/wm/product/category/tree")
        return [Category.model_validate(n) for n in (result or [])]

    def parent_breadcrumb(self, catalog_id: int) -> list[dict]:
        """指定カテゴリの親階層パンくず (生 dict をそのまま返す軽量 API)。

        レスポンス例: ``[{"categoryId": "308", "categoryNameEn": "Resistors",
        "categoryNameCn": "电阻"}, ...]``
        """
        result = self._c.get_json(
            "/ftps/wm/product/category/all/parent/level",
            params={"catalogId": catalog_id},
        )
        return list(result or [])
