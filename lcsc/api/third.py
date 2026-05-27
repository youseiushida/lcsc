"""サードパーティ流通在庫 API。

エンドポイント:
- ``POST /ftps/wm/search/third`` (キーワード or productCode)
- ``GET  /ftps/wm/search/has/third/stock``
"""
from __future__ import annotations

from typing import Any, Optional, TYPE_CHECKING

from ..models import ProductListPageThird

if TYPE_CHECKING:
    from ..client import LcscClient


# search/third の有効 sortField (実証)
THIRD_SORT_FIELDS = {"stock", "price", "brand", "model", "encapStandard", "productArrange"}


class ThirdPartyAPI:
    def __init__(self, client: "LcscClient") -> None:
        self._c = client

    def search(
        self,
        keyword: str,
        *,
        page: int = 1,
        page_size: int = 10,
        sort_field: Optional[str] = None,
        sort_type: str = "asc",
    ) -> ProductListPageThird:
        """キーワードでサードパーティ流通在庫を検索。"""
        body: dict[str, Any] = {
            "currentPage": page,
            "pageSize": page_size,
            "keyword": keyword,
        }
        if sort_field:
            if sort_field not in THIRD_SORT_FIELDS:
                raise ValueError(
                    f"sort_field must be one of {sorted(THIRD_SORT_FIELDS)}"
                )
            body["sortField"] = sort_field
            body["sortType"] = sort_type
        result = self._c.post_json("/ftps/wm/search/third", json=body)
        return ProductListPageThird.model_validate(result)

    def for_product(
        self,
        product_code: str,
        *,
        page: int = 1,
        page_size: int = 3,
    ) -> ProductListPageThird:
        """指定商品 (LCSC コード) に対するサードパーティ在庫 (商品詳細ページの「他で買う」と同じ)。"""
        body = {
            "currentPage": page,
            "pageSize": page_size,
            "productCode": product_code,
            "from": "detail",
        }
        result = self._c.post_json("/ftps/wm/search/third", json=body)
        return ProductListPageThird.model_validate(result)

    def has_stock(self, product_code: str) -> bool:
        """商品にサードパーティ在庫があるかの bool 単独取得。"""
        result = self._c.get_json(
            "/ftps/wm/search/has/third/stock",
            params={"productCode": product_code},
        )
        return bool(result)
