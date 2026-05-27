"""割引/ホット商品 API。

エンドポイント:
- ``POST /ftps/wm/discount/product/search/list``
- ``POST /ftps/wm/discount/product/search/param/group``
"""
from __future__ import annotations

from typing import Any, Optional, TYPE_CHECKING

from ..models import ProductListPage

if TYPE_CHECKING:
    from ..client import LcscClient


class DiscountAPI:
    def __init__(self, client: "LcscClient") -> None:
        self._c = client

    def list(
        self,
        *,
        hot_only: bool = False,
        catalog_ids: Optional[list[int]] = None,
        sort_field: Optional[str] = None,
        sort_type: str = "asc",
        page: int = 1,
        page_size: int = 16,
    ) -> ProductListPage:
        """割引商品リスト。``hot_only=True`` でホットのみ (~1046件)、False で通常割引。"""
        body: dict[str, Any] = {
            "currentPage": page,
            "pageSize": page_size,
            "isHot": 1 if hot_only else 0,
        }
        if catalog_ids:
            body["catalogIdList"] = catalog_ids
        if sort_field:
            body["sortField"] = sort_field
            body["sortType"] = sort_type
        result = self._c.post_json(
            "/ftps/wm/discount/product/search/list", json=body
        )
        return ProductListPage.model_validate(result)

    def param_groups(self) -> dict:
        """割引商品のフィルタ群 (Category + Manufacturer の 2 種類のみ)。"""
        result = self._c.post_json(
            "/ftps/wm/discount/product/search/param/group", json={}
        )
        return result or {}
