"""商品リスト・フィルタ・商品詳細 API。

エンドポイント:
- ``POST /ftps/wm/product/query/list``
- ``POST /ftps/wm/product/query/param/group``
- ``GET  /ftps/wm/product/detail``               (要 productCode + productId)
- ``GET  https://www.lcsc.com/product-detail/{code}.html``  (HTML フォールバック)
"""
from __future__ import annotations

import json
import re
from typing import Any, Iterator, Optional, TYPE_CHECKING

from ..errors import LcscError, LcscHTTPError, LcscProductNotFound
from ..models import ParamGroup, Product, ProductListPage

if TYPE_CHECKING:
    from ..client import LcscClient


_NEXT_DATA_RE = re.compile(
    r'<script[^>]*id="__NEXT_DATA__"[^>]*>(.*?)</script>',
    re.DOTALL,
)


# pageSize の API 上限 (Section 6 で実証)
MAX_PAGE_SIZE = 100
# totalRow の上限 (これ以上は深いページングできない)
MAX_TOTAL_ROW = 5000


class ProductAPI:
    def __init__(self, client: "LcscClient") -> None:
        self._c = client

    # --- 商品リスト ------------------------------------------------------------------

    def list(
        self,
        *,
        catalog_ids: Optional[list[int]] = None,
        keyword: str = "",
        global_keyword: str = "",
        scene: str = "",
        brand_ids: Optional[list[str]] = None,
        encap_values: Optional[list[str]] = None,
        product_arrange_list: Optional[list[str]] = None,
        param_map: Optional[dict[str, list[str]]] = None,
        in_stock: bool = False,
        other_suppliers: bool = False,
        asian_brand: bool = False,
        deals_only: bool = False,
        environment_only: bool = False,
        sort_field: Optional[str] = None,
        sort_type: str = "desc",
        page: int = 1,
        page_size: int = 25,
    ) -> ProductListPage:
        """``/ftps/wm/product/query/list`` の薄ラッパー。

        Section 6 (リクエストスキーマ) と Section "ページング/ソート上限" を参照。

        :param sort_field: ``price``, ``stock``, ``brand``, ``model``, ``encapStandard``,
                           ``productArrange`` のみ有効 (それ以外は無視される)
        """
        if page_size > MAX_PAGE_SIZE:
            raise ValueError(
                f"page_size must be <= {MAX_PAGE_SIZE} (LCSC API limit)"
            )
        if page < 1:
            raise ValueError("page must be >= 1")
        body: dict[str, Any] = {
            "keyword": keyword,
            "globalKeyword": global_keyword,
            "scene": scene or ("FULL_MATCH" if global_keyword else ""),
            "catalogIdList": catalog_ids or [],
            "brandIdList": brand_ids or [],
            "encapValueList": encap_values or [],
            "productArrangeList": product_arrange_list or [],
            "paramNameValueMap": param_map or {},
            "isStock": in_stock,
            "isOtherSuppliers": other_suppliers,
            "isAsianBrand": asian_brand,
            "isDeals": deals_only,
            "isEnvironment": environment_only,
            "currentPage": page,
            "pageSize": page_size,
        }
        if sort_field:
            body["sortField"] = sort_field
            body["sortType"] = sort_type
        result = self._c.post_json("/ftps/wm/product/query/list", json=body)
        return ProductListPage.model_validate(result)

    def iter_all(
        self,
        *,
        page_size: int = MAX_PAGE_SIZE,
        max_pages: Optional[int] = None,
        **list_kwargs: Any,
    ) -> Iterator[Product]:
        """``list()`` のページネーションを自動で回すジェネレータ。

        LCSC は ``totalRow`` 上限 5000 なので、最大 5000 件しか取れない。それ以上を
        取りたい場合は ``list_kwargs`` で絞り込みを増やすこと。

        :param max_pages: 上限ページ数 (None で totalPage まで)
        """
        page = 1
        while True:
            data = self.list(page=page, page_size=page_size, **list_kwargs)
            for p in data.data_list:
                yield p
            if page >= data.total_page:
                break
            if max_pages is not None and page >= max_pages:
                break
            page += 1

    # --- フィルタ群 ------------------------------------------------------------------

    def param_groups(
        self,
        *,
        catalog_ids: list[int],
        keyword: str = "",
        global_keyword: str = "",
        scene: str = "",
        brand_ids: Optional[list[str]] = None,
        encap_values: Optional[list[str]] = None,
        product_arrange_list: Optional[list[str]] = None,
        param_map: Optional[dict[str, list[str]]] = None,
        in_stock: bool = False,
        other_suppliers: bool = False,
        asian_brand: bool = False,
        deals_only: bool = False,
        environment_only: bool = False,
    ) -> ParamGroup:
        """``/ftps/wm/product/query/param/group`` — フィルタ選択肢を取得。

        :param catalog_ids: 必須。空だと API が空 dict を返す
        """
        body: dict[str, Any] = {
            "catalogIdList": catalog_ids,
            "brandIdList": brand_ids or [],
            "encapValueList": encap_values or [],
            "paramNameValueMap": param_map or {},
        }
        # オプショナルフィールド (省略しても通る)
        for k, v in (
            ("keyword", keyword),
            ("globalKeyword", global_keyword),
            ("scene", scene),
            ("productArrangeList", product_arrange_list or []),
            ("isStock", in_stock),
            ("isOtherSuppliers", other_suppliers),
            ("isAsianBrand", asian_brand),
            ("isDeals", deals_only),
            ("isEnvironment", environment_only),
        ):
            if v or v is False:  # bool フィールドは False でも送る
                body[k] = v
        result = self._c.post_json(
            "/ftps/wm/product/query/param/group", json=body
        )
        if not result:
            # 空 dict が返るケース (HAR でよく起きる)
            return ParamGroup(totalCount=0)
        return ParamGroup.model_validate(result)

    # --- 商品詳細 --------------------------------------------------------------------

    def detail(self, product_code: str, product_id: int) -> Product:
        """``/ftps/wm/product/detail`` の JSON API。

        ``productCode`` と ``productId`` の **両方** が必須。

        :raises LcscProductNotFound: 存在しない/廃番の productCode/productId
            (実 API は ``code=200`` + ``result=null`` または ``code=405`` の両方を返しうる)
        """
        result = self._c.get_json(
            "/ftps/wm/product/detail",
            params={"productCode": product_code, "productId": product_id},
        )
        if result is None:
            raise LcscProductNotFound(
                405, "This product does not exist.",
                endpoint="/ftps/wm/product/detail",
            )
        return Product.model_validate(result)

    def detail_by_code(self, product_code: str) -> Product:
        """商品詳細を ``productCode`` だけで取得 (HTML 経由)。

        ``__NEXT_DATA__`` JSON を抽出して ``Product`` を返す。レスポンスは ~660 KB あるので、
        ``productId`` も分かっているなら ``detail()`` の方が軽い。

        :raises LcscProductNotFound: ``dataIsNull`` のとき (廃番等)
        """
        url = f"{self._c.detail_html_url}/{product_code}.html"
        resp = self._c.request_raw("GET", url, absolute=True,
                                    headers={"accept": "text/html"})
        m = _NEXT_DATA_RE.search(resp.text)
        if not m:
            # 不正な productCode のとき Nuxt の 404 ページが返って __NEXT_DATA__ が無い
            raise LcscProductNotFound(
                405, "This product does not exist.", endpoint=url
            )
        try:
            data = json.loads(m.group(1))
        except ValueError as e:
            raise LcscError(f"__NEXT_DATA__ JSON parse failed: {e}") from e
        page_props = data.get("props", {}).get("pageProps", {})
        if page_props.get("dataIsNull"):
            raise LcscProductNotFound(
                405, "This product does not exist.", endpoint=url
            )
        web = page_props.get("webData")
        if not web:
            raise LcscProductNotFound(
                405, "This product does not exist.", endpoint=url
            )
        return Product.model_validate(web)

    def overview(self, product_code: str) -> dict:
        """HTML ページ専用の ``overviewData`` を返す (``productNameEn``, ``productFeaturesEn``,
        ``productIntroEn``, ``pdfApplicationAreasEn`` の長文説明)。

        商品によっては全フィールド null。
        """
        url = f"{self._c.detail_html_url}/{product_code}.html"
        resp = self._c.request_raw("GET", url, absolute=True,
                                    headers={"accept": "text/html"})
        m = _NEXT_DATA_RE.search(resp.text)
        if not m:
            raise LcscError(f"__NEXT_DATA__ not found in {url}")
        data = json.loads(m.group(1))
        return data.get("props", {}).get("pageProps", {}).get("overviewData") or {}
