"""LCSC API のレスポンス構造を pydantic v2 モデルで表現する。

設計方針:
- ``model_config = {"populate_by_name": True, "extra": "allow"}`` で API の未知フィールドを許容
- LCSC の camelCase をフィールド alias で受け、Pythonic な snake_case を露出
- "頻繁に使うフィールド" は型付きで明示。"あまり使わないがあると便利な大量のフィールド" は
  ``extra`` で受けて ``model_extra`` 経由でアクセスできる
- すべてのモデルは ``from_api(dict)`` クラスメソッドで生成、生の dict を保持しない (raw json は
  client で別途デバッグ用に保持)

詳細な仕様: ``docs/LCSC_API.md``
"""
from __future__ import annotations

from enum import Enum
from typing import Any, Optional, Sequence

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class SearchScene(str, Enum):
    """``/ftps/wm/search/v3/global`` が返す ``scene`` の全候補。"""

    FULL_MATCH = "FULL_MATCH"
    REDIRECT_PRODUCT_DETAIL = "REDIRECT_PRODUCT_DETAIL"
    REDIRECT_BRAND_DETAIL = "REDIRECT_BRAND_DETAIL"
    PARTIAL_MATCH = "PARTIAL_MATCH"
    NO_RESULT = "NO_RESULT"


class SuggestType(str, Enum):
    """``/ftps/wm/search/v2/pre`` が返す候補タイプ。"""

    CATEGORY = "Category"
    MANUFACTURER = "Manufacturer"
    QUERY = "Query"
    MPN = "MPN"


# ---------------------------------------------------------------------------
# 共通ベース
# ---------------------------------------------------------------------------


class _ApiModel(BaseModel):
    """すべての API モデルの共通設定。

    LCSC API は ``null`` を返すフィールドが多い (例: 空の ``paramVOList: null``,
    ``catalogVOS: null`` 等)。``model_validator(mode="before")`` で list[X] / dict[K,V]
    型のフィールドに ``None`` が来たら ``[]`` / ``{}`` に置換する。
    """

    model_config = ConfigDict(
        populate_by_name=True,
        extra="allow",
        str_strip_whitespace=False,
    )

    @model_validator(mode="before")
    @classmethod
    def _coerce_none_lists(cls, values: Any) -> Any:
        if not isinstance(values, dict):
            return values
        # サブクラスごとに list/dict 型フィールド名を 1 度だけ計算してキャッシュ
        cache = getattr(cls, "_LIST_DICT_FIELD_CACHE", None)
        if cache is None:
            list_set: set[str] = set()
            dict_set: set[str] = set()
            for fname, finfo in cls.model_fields.items():
                ann = finfo.annotation
                origin = getattr(ann, "__origin__", None)
                # Optional[list[...]] / Optional[dict[...]] は弾く (None 許容)
                if origin in (list, tuple):
                    list_set.add(finfo.alias or fname)
                    list_set.add(fname)
                elif origin is dict:
                    dict_set.add(finfo.alias or fname)
                    dict_set.add(fname)
            cache = (list_set, dict_set)
            cls._LIST_DICT_FIELD_CACHE = cache  # type: ignore[attr-defined]
        list_set, dict_set = cache
        for k, v in list(values.items()):
            if v is None and k in list_set:
                values[k] = []
            elif v is None and k in dict_set:
                values[k] = {}
        return values


# ---------------------------------------------------------------------------
# 価格 / 在庫
# ---------------------------------------------------------------------------


class LadderPrice(_ApiModel):
    """ladder pricing の 1 段階。

    通常の ``product/query/list`` レスポンスでは ``product_price`` (フォーマット済み文字列)
    と ``usd_price`` の両方が来るが、``search/third`` のサードパーティ商品の価格には
    ``product_price`` が無く ``currency_price`` のみのことがあるので Optional 扱い。
    """

    ladder: int
    product_price: Optional[str] = Field(default=None, alias="productPrice")
    """フォーマット済み文字列 ("5.2607" 等)。3rd-party では ``None``。"""
    usd_price: float = Field(alias="usdPrice")
    currency_price: float = Field(alias="currencyPrice")
    currency_symbol: str = Field(alias="currencySymbol")
    discount_rate: Optional[str] = Field(default=None, alias="discountRate")


class StockBucket(_ApiModel):
    """``domesticStockVO`` / ``overseasStockVO`` の中身。"""

    total: int = 0
    ship_immediately: int = Field(default=0, alias="shipImmediately")
    ship_3_days: int = Field(default=0, alias="ship3Days")


# ---------------------------------------------------------------------------
# スペック (商品詳細の paramVOList[])
# ---------------------------------------------------------------------------


class Spec(_ApiModel):
    """``paramVOList[]`` の 1 要素。"""

    param_code: Optional[str] = Field(default=None, alias="paramCode")
    param_name: Optional[str] = Field(default=None, alias="paramName")  # 中国語
    param_name_en: Optional[str] = Field(default=None, alias="paramNameEn")
    param_value: Optional[str] = Field(default=None, alias="paramValue")
    param_value_en: Optional[str] = Field(default=None, alias="paramValueEn")
    is_main: Optional[bool] = Field(default=None, alias="isMain")
    sort: Optional[int] = None
    sort_number: Optional[int] = Field(default=None, alias="sortNumber")


# ---------------------------------------------------------------------------
# Product (検索結果リスト & 商品詳細で共通の 62 フィールドモデル)
# ---------------------------------------------------------------------------


class Product(_ApiModel):
    """LCSC 商品の汎用モデル。``product/query/list`` と ``product/detail`` の両方で使う。

    62 フィールドあるが、よく使うものだけ型付きで露出する。残りは ``model_extra`` で生 dict
    アクセス可能。
    """

    # IDs
    product_id: int = Field(alias="productId")
    product_code: str = Field(alias="productCode")
    """LCSC 部品コード ("C475897" 等)"""

    # Description
    product_model: str = Field(alias="productModel")
    """メーカー型番"""
    product_name_en: Optional[str] = Field(default=None, alias="productNameEn")
    product_intro_en: Optional[str] = Field(default=None, alias="productIntroEn")
    product_desc_en: Optional[str] = Field(default=None, alias="productDescEn")
    product_key_attributes: Optional[str] = Field(default=None, alias="productKeyAttributes")
    title: Optional[str] = None

    # Brand
    brand_id: int = Field(alias="brandId")
    brand_name_en: str = Field(alias="brandNameEn")

    # Category (leaf)
    catalog_id: int = Field(alias="catalogId")
    catalog_name: Optional[str] = Field(default=None, alias="catalogName")
    parent_catalog_id: Optional[int] = Field(default=None, alias="parentCatalogId")
    parent_catalog_name: Optional[str] = Field(default=None, alias="parentCatalogName")

    # Packaging
    encap_standard: Optional[str] = Field(default=None, alias="encapStandard")
    product_arrange: Optional[str] = Field(default=None, alias="productArrange")
    product_unit: Optional[str] = Field(default=None, alias="productUnit")
    min_packet_unit: Optional[str] = Field(default=None, alias="minPacketUnit")
    min_packet_number: Optional[int] = Field(default=None, alias="minPacketNumber")
    min_buy_number: Optional[int] = Field(default=None, alias="minBuyNumber")
    max_buy_number: Optional[int] = Field(default=None, alias="maxBuyNumber")
    split: Optional[int] = None

    # Prices
    product_price_list: list[LadderPrice] = Field(
        default_factory=list, alias="productPriceList"
    )
    currency_type: Optional[str] = Field(default=None, alias="currencyType")
    currency_symbol: Optional[str] = Field(default=None, alias="currencySymbol")

    # Stock
    stock_number: int = Field(default=0, alias="stockNumber")
    stock_jiangsu: int = Field(default=0, alias="stockJs")
    stock_shenzhen: int = Field(default=0, alias="stockSz")
    wm_stock_hk: int = Field(default=0, alias="wmStockHk")
    domestic_stock: Optional[StockBucket] = Field(default=None, alias="domesticStockVO")
    overseas_stock: Optional[StockBucket] = Field(default=None, alias="overseasStockVO")

    # Media
    product_image_url: Optional[str] = Field(default=None, alias="productImageUrl")
    product_image_url_big: Optional[str] = Field(default=None, alias="productImageUrlBig")
    product_images: list[str] = Field(default_factory=list, alias="productImages")
    pdf_url: Optional[str] = Field(default=None, alias="pdfUrl")
    pdf_link_url: Optional[str] = Field(default=None, alias="pdfLinkUrl")
    url: Optional[str] = None

    # Specs (詳細ページのみ非空)
    param_vo_list: list[Spec] = Field(default_factory=list, alias="paramVOList")

    # Misc
    weight: Optional[float] = None
    product_weight: Optional[float] = Field(default=None, alias="productWeight")
    eccn: Optional[str] = None
    hts_map: dict[str, str] = Field(default_factory=dict, alias="htsMap")

    # Flags
    is_environment: Optional[bool] = Field(default=None, alias="isEnvironment")
    is_hot: Optional[bool] = Field(default=None, alias="isHot")
    is_pre_sale: Optional[bool] = Field(default=None, alias="isPreSale")
    is_reel: Optional[bool] = Field(default=None, alias="isReel")
    is_discount: Optional[bool] = Field(default=None, alias="isDiscount")
    is_asian_brand: Optional[bool] = Field(default=None, alias="isAsianBrand")
    is_mro: Optional[bool] = Field(default=None, alias="isMro")
    is_has_battery: Optional[bool] = Field(default=None, alias="isHasBattery")
    is_cable_category: Optional[bool] = Field(default=None, alias="isCableCategory")
    has_third_party_stock: Optional[bool] = Field(
        default=None, alias="hasThirdPartyStock"
    )

    # 検索結果の breadcrumb (1~6 階層)
    first_wm_catalog_id: Optional[int] = Field(default=None, alias="firstWmCatalogId")
    first_wm_catalog_name_en: Optional[str] = Field(default=None, alias="firstWmCatalogNameEn")
    second_wm_catalog_id: Optional[int] = Field(default=None, alias="secondWmCatalogId")
    second_wm_catalog_name_en: Optional[str] = Field(default=None, alias="secondWmCatalogNameEn")

    @field_validator("product_images", mode="before")
    @classmethod
    def _none_to_empty(cls, v: Any) -> Any:
        return v or []

    # 便利アクセサ ----------------------------------------------------------

    def price_at(self, qty: int) -> LadderPrice | None:
        """指定数量で適用される ladder 価格を返す (該当無しは None)。"""
        applicable: list[LadderPrice] = [p for p in self.product_price_list if p.ladder <= qty]
        return max(applicable, key=lambda p: p.ladder) if applicable else None

    @property
    def detail_url(self) -> str:
        """商品詳細ページの URL。"""
        return f"https://www.lcsc.com/product-detail/{self.product_code}.html"


# ---------------------------------------------------------------------------
# Product (ホーム人気商品用、フィールド少なめ)
# ---------------------------------------------------------------------------


class PopularProduct(_ApiModel):
    """``/ftps/wm/home/popular/products`` の要素。Product よりフィールド少なめ。"""

    product_code: str = Field(alias="productCode")
    product_model: str = Field(alias="productModel")
    brand_id: int = Field(alias="brandId")
    brand_name_en: str = Field(alias="brandNameEn")
    catalog_id: Optional[int] = Field(default=None, alias="catalogId")
    catalog_name_en: Optional[str] = Field(default=None, alias="catalogNameEn")
    product_image_url: Optional[str] = Field(default=None, alias="productImageUrl")
    product_price_list: list[LadderPrice] = Field(
        default_factory=list, alias="productPriceList"
    )
    stock_number: int = Field(default=0, alias="stockNumber")
    min_packet_number: Optional[int] = Field(default=None, alias="minPacketNumber")
    product_ladder: Optional[int] = Field(default=None, alias="productLadder")
    product_ladder_price: Optional[str] = Field(default=None, alias="productLadderPrice")
    ladder_discount_rate: Optional[str] = Field(default=None, alias="ladderDiscountRate")


# ---------------------------------------------------------------------------
# Third-party (waldom 等)
# ---------------------------------------------------------------------------


class ThirdPartyProduct(_ApiModel):
    """``/ftps/wm/search/third`` が返すサードパーティ流通在庫の商品。"""

    product_code: Optional[str] = Field(default=None, alias="productCode")
    product_model: str = Field(alias="productModel")
    product_code_manufacturer: Optional[str] = Field(
        default=None, alias="productCodeManufacturer"
    )
    brand_id: Optional[int] = Field(default=None, alias="brandId")
    brand_name_en: Optional[str] = Field(default=None, alias="brandNameEn")
    lc_order_brand_name_en: Optional[str] = Field(
        default=None, alias="lcOrderBrandNameEn"
    )
    encap_standard: Optional[str] = Field(default=None, alias="encapStandard")
    product_intro_en: Optional[str] = Field(default=None, alias="productIntroEn")
    product_image_url: Optional[str] = Field(default=None, alias="productImageUrl")
    pdf_url: Optional[str] = Field(default=None, alias="pdfUrl")
    product_price_list: list[LadderPrice] = Field(
        default_factory=list, alias="productPriceList"
    )
    stock_number: int = Field(default=0, alias="stockNumber")
    min_packet_number: Optional[int] = Field(default=None, alias="minPacketNumber")
    min_buy_number: Optional[int] = Field(default=None, alias="minBuyNumber")
    split: Optional[int] = None
    delivery_time_way_days: list[int] = Field(
        default_factory=list, alias="deliveryTimeWayDays"
    )
    vendor_code: Optional[str] = Field(default=None, alias="vendorCode")
    batch_number: Optional[str] = Field(default=None, alias="batchNumber")
    place_of_origin: Optional[str] = Field(default=None, alias="placeOfOrigin")
    eccn: Optional[str] = None
    product_source: Optional[str] = Field(default=None, alias="productSource")
    supply_channel_type: Optional[str] = Field(default=None, alias="supplyChannelType")
    is_onsale: Optional[bool] = Field(default=None, alias="isOnsale")
    is_environment: Optional[bool] = Field(default=None, alias="isEnvironment")
    weight: Optional[float] = None


# ---------------------------------------------------------------------------
# ページング
# ---------------------------------------------------------------------------


class ProductListPage(_ApiModel):
    """``/ftps/wm/product/query/list`` レスポンスの ``result``。"""

    curr_page: int = Field(alias="currPage")
    page_row: int = Field(alias="pageRow")
    total_page: int = Field(alias="totalPage")
    total_row: int = Field(alias="totalRow")
    """LCSC は totalRow 上限 5000 (Section 6 参照)"""
    data_list: list[Product] = Field(default_factory=list, alias="dataList")

    def __iter__(self):  # type: ignore[override]
        return iter(self.data_list)

    def __len__(self) -> int:
        return len(self.data_list)


class ProductListPageThird(_ApiModel):
    """``/ftps/wm/search/third`` レスポンスの ``result``。

    フィールド名が ``product/query/list`` と微妙に違う (totalCount, productList)。
    """

    total_count: int = Field(alias="totalCount")
    current_page: int = Field(alias="currentPage")
    page_size: int = Field(alias="pageSize")
    current_count: int = Field(alias="currentCount")
    product_list: list[ThirdPartyProduct] = Field(
        default_factory=list, alias="productList"
    )

    def __iter__(self):  # type: ignore[override]
        return iter(self.product_list)

    def __len__(self) -> int:
        return len(self.product_list)


# ---------------------------------------------------------------------------
# フィルタ (param/group)
# ---------------------------------------------------------------------------


class ParamDetail(_ApiModel):
    """``paramNameValueMap[K].paramDetailList[]`` の要素。"""

    name: str
    is_range: bool = Field(default=False, alias="isRange")
    standard_unit_value: Optional[str] = Field(default=None, alias="standardUnitValue")
    standard_unit_end_value: Optional[str] = Field(
        default=None, alias="standardUnitEndValue"
    )


class ParamValueMap(_ApiModel):
    """``paramNameValueMap[K]`` の dict 値。"""

    param_detail_list: list[ParamDetail] = Field(
        default_factory=list, alias="paramDetailList"
    )
    unit_list: list[str] = Field(default_factory=list, alias="unitList")
    unit_conversion_map: dict[str, float] = Field(
        default_factory=dict, alias="unitConversionMap"
    )


class _NameOnly(_ApiModel):
    name: str


class _IdName(_ApiModel):
    id: str
    name: str


class ParamGroup(_ApiModel):
    """``/ftps/wm/product/query/param/group`` レスポンスの ``result``。

    各フィルタを **辞書** で保持。アクセスは ``param_group["Voltage - Supply"]`` のように。
    """

    total_count: int = Field(alias="totalCount")
    package_options: list[_NameOnly] = Field(default_factory=list, alias="Package")
    manufacturer_options: list[_IdName] = Field(
        default_factory=list, alias="Manufacturer"
    )
    packaging_options: list[_NameOnly] = Field(default_factory=list, alias="Packaging")
    param_name_value_map: dict[str, ParamValueMap] = Field(
        default_factory=dict, alias="paramNameValueMap"
    )

    def packages(self) -> list[str]:
        """利用可能なパッケージ名一覧 (``encapValueList`` に渡せる)。"""
        return [p.name for p in self.package_options]

    def manufacturers(self) -> list[tuple[str, str]]:
        """``[(brand_id, brand_name), ...]`` (``brandIdList`` には id を渡す)。"""
        return [(m.id, m.name) for m in self.manufacturer_options]

    def packagings(self) -> list[str]:
        """利用可能な梱包名一覧 (``productArrangeList`` に渡せる)。"""
        return [p.name for p in self.packaging_options]


# ---------------------------------------------------------------------------
# カテゴリ
# ---------------------------------------------------------------------------


class CategoryNode(_ApiModel):
    """``/ftps/wm/home/category`` のノード。再帰的に ``child_category_list`` を持つ。"""

    category_id: int = Field(alias="categoryId")
    category_name_en: str = Field(alias="categoryNameEn")
    category_name_cn: Optional[str] = Field(default=None, alias="categoryNameCn")
    parent_id: Optional[int] = Field(default=None, alias="parentId")
    product_number: Optional[int] = Field(default=None, alias="productNumber")
    hs_code: Optional[str] = Field(default=None, alias="hsCode")
    us_tax_code: Optional[str] = Field(default=None, alias="usTaxCode")
    main_category_code: Optional[str] = Field(default=None, alias="mainCategoryCode")
    main_category_name: Optional[str] = Field(default=None, alias="mainCategoryName")
    child_category_list: list["CategoryNode"] = Field(
        default_factory=list, alias="childCategoryList"
    )

    def walk(self):
        """自身と全子孫を順に yield する DFS 走査。"""
        yield self
        for c in self.child_category_list:
            yield from c.walk()

    def leaves(self) -> list["CategoryNode"]:
        """子を持たないリーフカテゴリ一覧 (検索の ``catalogIdList`` に使える)。"""
        return [n for n in self.walk() if not n.child_category_list]


class Category(_ApiModel):
    """``/ftps/wm/product/category/tree`` のノード (フラットなマスター用)。

    ``CategoryNode`` とフィールド名が少し違うことに注意 (``childrenList`` vs
    ``childCategoryList``, ``enCategoryCode`` 追加)。
    """

    category_id: int = Field(alias="categoryId")
    category_name_en: str = Field(alias="categoryNameEn")
    category_name_cn: Optional[str] = Field(default=None, alias="categoryNameCn")
    en_category_code: Optional[str] = Field(default=None, alias="enCategoryCode")
    en_parent_code: Optional[str] = Field(default=None, alias="enParentCode")
    children_list: list["Category"] = Field(default_factory=list, alias="childrenList")


# ---------------------------------------------------------------------------
# ブランド (メーカー)
# ---------------------------------------------------------------------------


class Brand(_ApiModel):
    """``brandVOS[]`` 等で出る軽量なブランド参照。"""

    brand_id: int = Field(alias="brandId")
    brand_name_en: str = Field(alias="brandNameEn")
    product_num: Optional[int] = Field(default=None, alias="productNum")


class BrandRef(_ApiModel):
    """``catalogVOS[]`` の参照用ノード (brand/detail の取扱カテゴリ表示で使う)。"""

    catalog_id: int = Field(alias="catalogId")
    catalog_name_en: str = Field(alias="catalogNameEn")
    parent_id: Optional[int] = Field(default=None, alias="parentId")
    parent_name: Optional[str] = Field(default=None, alias="parentName")
    child_catelogs: list["BrandRef"] = Field(
        default_factory=list, alias="childCatelogs"
    )
    product_num: Optional[int] = Field(default=None, alias="productNum")
    level: Optional[int] = None
    is_leaf: Optional[bool] = Field(default=None, alias="isLeaf")


class BrandDetail(_ApiModel):
    """``/ftps/wm/product/brand/detail/{brandId}`` レスポンス。"""

    brand_id: int = Field(alias="brandId")
    brand_name_en: str = Field(alias="brandNameEn")
    brand_image_url: Optional[str] = Field(default=None, alias="brandImageUrl")
    company_intro_en: Optional[str] = Field(default=None, alias="companyIntroEn")
    brand_level: Optional[str] = Field(default=None, alias="brandLevel")
    """例: "internation", "tai", "cn", "domestic" 等"""
    is_authorized_brand: Optional[bool] = Field(
        default=None, alias="isAuthorizedBrand"
    )
    is_asian_brand: Optional[bool] = Field(default=None, alias="isAsianBrand")
    catalog_vos: list[BrandRef] = Field(default_factory=list, alias="catalogVOS")


# ---------------------------------------------------------------------------
# サジェスト
# ---------------------------------------------------------------------------


class SuggestItem(_ApiModel):
    """サジェスト 1 項目。"""

    key: str
    value: str
    highlight: Optional[str] = None


class SuggestGroup(_ApiModel):
    """サジェストのタイプグループ ("Category", "Manufacturer", "Query", "MPN")。"""

    type: str
    result_list: list[SuggestItem] = Field(default_factory=list, alias="resultList")


# ---------------------------------------------------------------------------
# 検索シナリオ判定 (v3/global)
# ---------------------------------------------------------------------------


class CatalogRef(_ApiModel):
    """``catalogVOS[]`` の再帰ノード (v3/global)。"""

    catalog_id: int = Field(alias="catalogId")
    catalog_name_en: Optional[str] = Field(default=None, alias="catalogNameEn")
    catalog_name: Optional[str] = Field(default=None, alias="catalogName")
    parent_id: Optional[int] = Field(default=None, alias="parentId")
    parent_name: Optional[str] = Field(default=None, alias="parentName")
    child_catelogs: list["CatalogRef"] = Field(default_factory=list, alias="childCatelogs")
    product_num: Optional[int] = Field(default=None, alias="productNum")
    level: Optional[int] = None
    is_leaf: Optional[bool] = Field(default=None, alias="isLeaf")
    relation_product_image: Optional[str] = Field(default=None, alias="relationProductImage")


class TopCatalog(_ApiModel):
    """``topResults[]`` の要素。"""

    catalog_id: int = Field(alias="catalogId")
    catalog_name_en: str = Field(alias="catalogNameEn")
    parent_id: Optional[int] = Field(default=None, alias="parentId")
    parent_name: Optional[str] = Field(default=None, alias="parentName")
    level: Optional[int] = None
    product_num: int = Field(alias="productNum")
    root_catalog_id: Optional[int] = Field(default=None, alias="rootCatalogId")
    root_catalog_name: Optional[str] = Field(default=None, alias="rootCatalogName")
    relation_product_image: Optional[str] = Field(default=None, alias="relationProductImage")


class SearchEngineProcess(_ApiModel):
    """検索エンジンの判定情報。"""

    preprocessed_content: Optional[str] = Field(default=None, alias="preprocessedContent")
    search_valid_word: Optional[str] = Field(default=None, alias="searchValidWord")
    judge_process: Optional[str] = Field(default=None, alias="judgeProcess")
    judge_success_type: list[str] = Field(default_factory=list, alias="judgeSuccessType")


class ProductDetailRedirect(_ApiModel):
    """scene=REDIRECT_PRODUCT_DETAIL のときの ``tipProductDetailUrlVO``。"""

    product_code: str = Field(alias="productCode")
    product_model: Optional[str] = Field(default=None, alias="productModel")
    brand_name_en: Optional[str] = Field(default=None, alias="brandNameEn")
    catalog_name: Optional[str] = Field(default=None, alias="catalogName")


class BrandRedirect(_ApiModel):
    """scene=REDIRECT_BRAND_DETAIL のときの ``brandUrlMap``。"""

    brand_id: str = Field(alias="brandId")


class SearchDispatch(_ApiModel):
    """``/ftps/wm/search/v3/global`` レスポンスの ``result``。

    シナリオによって埋まるフィールドが違う (Section 4 参照)。
    """

    scene: SearchScene
    is_to_category: Optional[bool] = Field(default=None, alias="isToCategory")
    is_to_detail: Optional[bool] = Field(default=None, alias="isToDetail")
    is_to_brand: Optional[bool] = Field(default=None, alias="isToBrand")
    total_count: Optional[int] = Field(default=None, alias="totalCount")
    brand_vos: list[Brand] = Field(default_factory=list, alias="brandVOS")
    catalog_vos: Optional[list[CatalogRef]] = Field(default=None, alias="catalogVOS")
    wm_catalog_vos: Optional[list[CatalogRef]] = Field(default=None, alias="wmCatalogVOS")
    top_results: Optional[list[TopCatalog]] = Field(default=None, alias="topResults")
    exact_match_result: Optional[list[Product]] = Field(
        default=None, alias="exactMatchResult"
    )
    tip_product_detail_url_vo: Optional[ProductDetailRedirect] = Field(
        default=None, alias="tipProductDetailUrlVO"
    )
    brand_url_map: Optional[BrandRedirect] = Field(default=None, alias="brandUrlMap")
    search_engine_process: Optional[SearchEngineProcess] = Field(
        default=None, alias="searchEngineProcess"
    )

    @field_validator("brand_vos", mode="before")
    @classmethod
    def _none_to_empty(cls, v: Any) -> Any:
        return v or []


# ---------------------------------------------------------------------------
# 高レベル search() の戻り値
# ---------------------------------------------------------------------------


class SearchResult(_ApiModel):
    """``LcscClient.search(keyword)`` の戻り値。シーンに応じて中身が異なる。

    ``result.kind`` で分岐:
      - ``"product"``: 単一商品確定 (REDIRECT_PRODUCT_DETAIL / FULL_MATCH+exactMatchResult)
      - ``"product_list"``: 商品リスト (FULL_MATCH + topResults で list を取った)
      - ``"brand"``: ブランド確定 (REDIRECT_BRAND_DETAIL)
      - ``"partial"``: 部分一致 (PARTIAL_MATCH; brand 候補のみ)
      - ``"empty"``: NO_RESULT
    """

    kind: str
    scene: SearchScene
    keyword: str

    # kind=="product" or "product_list" の中身
    product: Optional[Product] = None
    product_list: Optional[ProductListPage] = None
    catalog_id: Optional[int] = None

    # kind=="brand"
    brand: Optional[BrandDetail] = None

    # kind=="partial"
    candidate_brands: list[Brand] = Field(default_factory=list)

    # 元のシーン判定結果 (高度な利用向け)
    dispatch: Optional[SearchDispatch] = None

    @property
    def is_product(self) -> bool:
        return self.kind == "product"

    @property
    def is_product_list(self) -> bool:
        return self.kind == "product_list"

    @property
    def is_brand(self) -> bool:
        return self.kind == "brand"

    @property
    def is_empty(self) -> bool:
        return self.kind == "empty"


# pydantic の forward ref 解決
CategoryNode.model_rebuild()
Category.model_rebuild()
BrandRef.model_rebuild()
CatalogRef.model_rebuild()
