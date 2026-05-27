"""``/ftps/wm/search/v3/global`` (シーン判定) と高レベル ``search()`` の実装。"""
from __future__ import annotations

from typing import TYPE_CHECKING, Optional

from ..errors import LcscError, LcscProductNotFound
from ..models import (
    Brand,
    Product,
    SearchDispatch,
    SearchResult,
    SearchScene,
)

if TYPE_CHECKING:
    from ..client import LcscClient


class SearchAPI:
    """検索シナリオ判定と高レベル search。"""

    def __init__(self, client: "LcscClient") -> None:
        self._c = client

    def dispatch(
        self,
        keyword: str,
        *,
        second_keyword: str = "",
        brand_ids: Optional[list[str]] = None,
        catalog_ids: Optional[list[int]] = None,
        in_stock: bool = False,
        asian_brand: bool = False,
        deals_only: bool = False,
        environment_only: bool = False,
    ) -> SearchDispatch:
        """``/ftps/wm/search/v3/global`` を叩いてシーン判定結果を返す。"""
        body = {
            "keyword": keyword,
            "secondKeyword": second_keyword,
            "brandIdList": brand_ids or [],
            "catalogIdList": catalog_ids or [],
            "isStock": in_stock,
            "isAsianBrand": asian_brand,
            "isDeals": deals_only,
            "isEnvironment": environment_only,
        }
        result = self._c.post_json("/ftps/wm/search/v3/global", json=body)
        if not result:
            # 空 dict が返るシナリオ (HAR で確認した稀ケース)
            return SearchDispatch(scene=SearchScene.NO_RESULT)
        return SearchDispatch.model_validate(result)

    def search(
        self,
        keyword: str,
        *,
        list_page_size: int = 25,
        fetch_full_detail: bool = True,
    ) -> SearchResult:
        """高レベル: シーン分岐して最適な結果を返す。

        詳細は ``LcscClient.search`` の docstring 参照。
        """
        sc = self.dispatch(keyword)

        # === ブランド完全一致 ===
        if sc.scene == SearchScene.REDIRECT_BRAND_DETAIL and sc.brand_url_map:
            brand = self._c.brand.detail(int(sc.brand_url_map.brand_id))
            return SearchResult(
                kind="brand",
                scene=sc.scene,
                keyword=keyword,
                brand=brand,
                dispatch=sc,
            )

        # === 商品コード完全一致 ===
        if sc.scene == SearchScene.REDIRECT_PRODUCT_DETAIL and sc.tip_product_detail_url_vo:
            tip = sc.tip_product_detail_url_vo
            if fetch_full_detail:
                # productCode → HTML 経由で詳細取得 (productId が無いので)
                try:
                    product = self._c.product.detail_by_code(tip.product_code)
                except LcscProductNotFound:
                    # 廃番のケース。tip の情報だけで最小限を返す
                    product = self._product_from_tip(tip)
            else:
                product = self._product_from_tip(tip)
            return SearchResult(
                kind="product",
                scene=sc.scene,
                keyword=keyword,
                product=product,
                dispatch=sc,
            )

        # === FULL_MATCH ===
        if sc.scene == SearchScene.FULL_MATCH:
            # exactMatchResult があれば即返す (1 API コール完結)
            em = sc.exact_match_result or []
            if em:
                return SearchResult(
                    kind="product",
                    scene=sc.scene,
                    keyword=keyword,
                    product=em[0],
                    dispatch=sc,
                )
            # topResults があれば最初の catalog で list 取得
            top = sc.top_results or []
            if top:
                cid = top[0].catalog_id
                page = self._c.product.list(
                    catalog_ids=[cid],
                    global_keyword=keyword,
                    scene="FULL_MATCH",
                    page_size=list_page_size,
                )
                return SearchResult(
                    kind="product_list",
                    scene=sc.scene,
                    keyword=keyword,
                    product_list=page,
                    catalog_id=cid,
                    dispatch=sc,
                )
            # topResults も exactMatchResult も無い → fallback to NO_RESULT
            return SearchResult(
                kind="empty",
                scene=sc.scene,
                keyword=keyword,
                dispatch=sc,
            )

        # === PARTIAL_MATCH ===
        if sc.scene == SearchScene.PARTIAL_MATCH:
            return SearchResult(
                kind="partial",
                scene=sc.scene,
                keyword=keyword,
                candidate_brands=sc.brand_vos,
                dispatch=sc,
            )

        # === NO_RESULT ===
        return SearchResult(
            kind="empty",
            scene=sc.scene,
            keyword=keyword,
            dispatch=sc,
        )

    # --- helpers ----------------------------------------------------------

    @staticmethod
    def _product_from_tip(tip) -> Product:  # type: ignore[no-untyped-def]
        """tipProductDetailUrlVO の 4 フィールドから最低限の Product を組み立てる。

        ``fetch_full_detail=False`` のとき、または商品が廃番化されて詳細取得に
        失敗した場合のフォールバック。
        """
        return Product.model_validate(
            {
                "productId": 0,
                "productCode": tip.product_code,
                "productModel": tip.product_model or "",
                "brandId": 0,
                "brandNameEn": tip.brand_name_en or "",
                "catalogId": 0,
                "catalogName": tip.catalog_name,
            }
        )
