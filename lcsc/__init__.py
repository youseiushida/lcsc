"""LCSC 非公式 Python クライアント。

LCSC Electronics (www.lcsc.com) の検索・商品情報・データシート取得用のクライアントライブラリ。
詳細な API 仕様は docs/LCSC_API.md を参照。

基本的な使い方:

    >>> from lcsc import LcscClient
    >>> with LcscClient() as c:
    ...     result = c.search("CYPD3120-40LQXI")
    ...     if result.is_product:
    ...         product = result.product
    ...         print(product.product_code, product.product_model)
    ...         c.datasheet.download(product, "out.pdf")
"""
from __future__ import annotations

from .client import LcscClient
from .errors import (
    LcscError,
    LcscHTTPError,
    LcscAPIError,
    LcscInvalidField,
    LcscProductNotFound,
    LcscNotFound,
    LcscWAFBlocked,
    LcscServerError,
)
from .models import (
    SearchScene,
    SuggestType,
    Brand,
    BrandDetail,
    Category,
    CategoryNode,
    LadderPrice,
    StockBucket,
    Spec,
    Product,
    PopularProduct,
    ThirdPartyProduct,
    ProductListPage,
    ProductListPageThird,
    ParamGroup,
    ParamDetail,
    ParamValueMap,
    BrandRef,
    CatalogRef,
    SuggestGroup,
    SuggestItem,
    SearchResult,
    SearchDispatch,
    ProductDetailRedirect,
    BrandRedirect,
    SearchEngineProcess,
    TopCatalog,
)

__all__ = [
    "LcscClient",
    # errors
    "LcscError",
    "LcscHTTPError",
    "LcscAPIError",
    "LcscInvalidField",
    "LcscProductNotFound",
    "LcscNotFound",
    "LcscWAFBlocked",
    "LcscServerError",
    # enums
    "SearchScene",
    "SuggestType",
    # models
    "Brand",
    "BrandDetail",
    "Category",
    "CategoryNode",
    "LadderPrice",
    "StockBucket",
    "Spec",
    "Product",
    "PopularProduct",
    "ThirdPartyProduct",
    "ProductListPage",
    "ProductListPageThird",
    "ParamGroup",
    "ParamDetail",
    "ParamValueMap",
    "BrandRef",
    "CatalogRef",
    "SuggestGroup",
    "SuggestItem",
    "SearchResult",
    "SearchDispatch",
    "ProductDetailRedirect",
    "BrandRedirect",
    "SearchEngineProcess",
    "TopCatalog",
]

__version__ = "0.1.0"
