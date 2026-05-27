"""``lcsc.models`` の pydantic モデル検証テスト。

実フィクスチャ JSON から model_validate して、想定通りにフィールドが取れることを確認。
"""
from __future__ import annotations

import pytest

from lcsc.models import (
    BrandDetail,
    Category,
    CategoryNode,
    LadderPrice,
    ParamGroup,
    PopularProduct,
    Product,
    ProductListPage,
    ProductListPageThird,
    SearchDispatch,
    SearchScene,
    SuggestGroup,
)


# ---------------------------------------------------------------------------
# Product
# ---------------------------------------------------------------------------


def test_product_from_detail_api(fx):
    raw = fx("product_detail_c475897.json")
    p = Product.model_validate(raw["result"])
    assert p.product_code == "C475897"
    assert p.product_model == "CYPD3120-40LQXI"
    assert p.brand_name_en == "Infineon/CYPRESS"
    assert p.brand_id == 199
    assert p.catalog_id == 949
    assert p.catalog_name == "Interface Controllers"
    assert p.encap_standard == "QFN-40-EP(6x6)"
    assert p.currency_type == "USD"
    assert p.currency_symbol == "$"
    assert p.eccn == "EAR99"
    assert p.is_environment is True
    assert len(p.product_price_list) >= 1
    assert isinstance(p.product_price_list[0], LadderPrice)
    assert p.pdf_url and p.pdf_url.startswith("https://datasheet.lcsc.com")
    # hts_map は dict
    assert "US" in p.hts_map or "CN" in p.hts_map


def test_product_price_at_picks_closest_ladder():
    p = Product.model_validate({
        "productId": 1, "productCode": "C1", "productModel": "X",
        "brandId": 1, "brandNameEn": "B", "catalogId": 1,
        "productPriceList": [
            {"ladder": 1, "productPrice": "10", "usdPrice": 10.0,
             "currencyPrice": 10.0, "currencySymbol": "$"},
            {"ladder": 10, "productPrice": "5", "usdPrice": 5.0,
             "currencyPrice": 5.0, "currencySymbol": "$"},
            {"ladder": 100, "productPrice": "2", "usdPrice": 2.0,
             "currencyPrice": 2.0, "currencySymbol": "$"},
        ],
    })
    assert p.price_at(1).ladder == 1
    assert p.price_at(5).ladder == 1
    assert p.price_at(10).ladder == 10
    assert p.price_at(99).ladder == 10
    assert p.price_at(100).ladder == 100
    assert p.price_at(10000).ladder == 100


def test_product_price_at_returns_none_when_below_min():
    p = Product.model_validate({
        "productId": 1, "productCode": "C1", "productModel": "X",
        "brandId": 1, "brandNameEn": "B", "catalogId": 1,
        "productPriceList": [
            {"ladder": 10, "productPrice": "5", "usdPrice": 5.0,
             "currencyPrice": 5.0, "currencySymbol": "$"},
        ],
    })
    assert p.price_at(1) is None
    assert p.price_at(9) is None


def test_product_detail_url():
    p = Product.model_validate({
        "productId": 1, "productCode": "C123", "productModel": "X",
        "brandId": 1, "brandNameEn": "B", "catalogId": 1,
    })
    assert p.detail_url == "https://www.lcsc.com/product-detail/C123.html"


# ---------------------------------------------------------------------------
# ProductListPage
# ---------------------------------------------------------------------------


def test_product_list_page(fx):
    raw = fx("product_list_cypd3120.json")
    page = ProductListPage.model_validate(raw["result"])
    assert page.total_row >= 1
    assert page.curr_page == 1
    assert len(page) == len(page.data_list)
    for p in page:
        assert isinstance(p, Product)


# ---------------------------------------------------------------------------
# ThirdParty
# ---------------------------------------------------------------------------


def test_third_party_search(fx):
    raw = fx("third_search_displayport.json")
    page = ProductListPageThird.model_validate(raw["result"])
    assert page.total_count >= 1
    assert len(page) >= 1
    for p in page:
        # サードパーティでは product_source / supply_channel_type が埋まる
        assert p.product_model


def test_third_party_for_product(fx):
    raw = fx("third_for_product_c475897.json")
    page = ProductListPageThird.model_validate(raw["result"])
    assert len(page) >= 1
    first = page.product_list[0]
    assert first.product_code == "C475897"


# ---------------------------------------------------------------------------
# ParamGroup
# ---------------------------------------------------------------------------


def test_param_group_cat949(fx):
    raw = fx("param_group_cat949.json")
    pg = ParamGroup.model_validate(raw["result"])
    assert pg.total_count > 0
    pkgs = pg.packages()
    assert len(pkgs) > 0
    mfgs = pg.manufacturers()
    assert all(isinstance(m, tuple) and len(m) == 2 for m in mfgs)
    # paramNameValueMap は動的属性
    assert isinstance(pg.param_name_value_map, dict)


def test_param_group_has_range_filter(fx):
    raw = fx("param_group_cat949.json")
    pg = ParamGroup.model_validate(raw["result"])
    # 数値レンジフィルタは isRange=True
    has_range = False
    for pname, pmap in pg.param_name_value_map.items():
        for d in pmap.param_detail_list:
            if d.is_range:
                has_range = True
                assert d.standard_unit_value is not None
                break
        if has_range:
            break
    assert has_range, "expected at least one range filter in cat 949"


# ---------------------------------------------------------------------------
# CategoryNode / Category
# ---------------------------------------------------------------------------


def test_home_category_tree(fx):
    raw = fx("home_category_mini.json")
    tops = [CategoryNode.model_validate(n) for n in raw["result"]]
    assert len(tops) == 16  # ホームの 16 トップ
    for n in tops:
        assert n.category_id > 0
        assert n.category_name_en
        # mini なので子は無し
        assert n.child_category_list == []


def test_category_tree_master(fx):
    raw = fx("category_tree_mini.json")
    tops = [Category.model_validate(n) for n in raw["result"]]
    # マスターは 40 トップ
    assert len(tops) >= 40
    for n in tops:
        assert n.category_id > 0
        assert n.category_name_en


def test_category_walk_and_leaves():
    n = CategoryNode.model_validate({
        "categoryId": 1, "categoryNameEn": "Root", "parentId": None,
        "childCategoryList": [
            {
                "categoryId": 2, "categoryNameEn": "Child1", "parentId": 1,
                "childCategoryList": [
                    {"categoryId": 4, "categoryNameEn": "Leaf1",
                     "parentId": 2, "childCategoryList": []},
                ],
            },
            {"categoryId": 3, "categoryNameEn": "Child2", "parentId": 1,
             "childCategoryList": []},
        ],
    })
    walked = list(n.walk())
    assert [x.category_id for x in walked] == [1, 2, 4, 3]
    leaves = n.leaves()
    assert sorted(l.category_id for l in leaves) == [3, 4]


# ---------------------------------------------------------------------------
# BrandDetail
# ---------------------------------------------------------------------------


def test_brand_detail_infineon(fx):
    raw = fx("brand_detail_infineon.json")
    b = BrandDetail.model_validate(raw["result"])
    assert b.brand_id == 199
    assert "Infineon" in b.brand_name_en or "CYPRESS" in b.brand_name_en
    assert b.brand_image_url and "manufacturer/199" in b.brand_image_url
    assert b.brand_level  # 何かしらのレベル文字列


def test_brand_detail_yageo_is_tai(fx):
    raw = fx("brand_detail_yageo.json")
    b = BrandDetail.model_validate(raw["result"])
    assert b.brand_id == 396
    assert b.brand_name_en == "YAGEO"
    assert b.brand_level == "tai"
    assert b.is_asian_brand is True


# ---------------------------------------------------------------------------
# SearchDispatch (各 scene)
# ---------------------------------------------------------------------------


def test_dispatch_full_match_exact(fx):
    raw = fx("search_v3_full_match.json")
    sd = SearchDispatch.model_validate(raw["result"])
    assert sd.scene == SearchScene.FULL_MATCH
    # CYPD3120-40LQXI は完全一致で exactMatchResult あり
    assert sd.exact_match_result and len(sd.exact_match_result) >= 1
    p = sd.exact_match_result[0]
    assert p.product_model == "CYPD3120-40LQXI"


def test_dispatch_full_match_topresults(fx):
    raw = fx("search_v3_full_match_topresults.json")
    sd = SearchDispatch.model_validate(raw["result"])
    assert sd.scene == SearchScene.FULL_MATCH
    assert sd.top_results and len(sd.top_results) >= 1
    assert sd.top_results[0].catalog_id > 0


def test_dispatch_redirect_product(fx):
    raw = fx("search_v3_redirect_product.json")
    sd = SearchDispatch.model_validate(raw["result"])
    assert sd.scene == SearchScene.REDIRECT_PRODUCT_DETAIL
    assert sd.is_to_detail is True
    assert sd.tip_product_detail_url_vo
    assert sd.tip_product_detail_url_vo.product_code == "C475897"


def test_dispatch_redirect_brand(fx):
    raw = fx("search_v3_redirect_brand.json")
    sd = SearchDispatch.model_validate(raw["result"])
    assert sd.scene == SearchScene.REDIRECT_BRAND_DETAIL
    assert sd.is_to_brand is True
    assert sd.brand_url_map
    assert sd.brand_url_map.brand_id  # 文字列 (YAGEO=396)


def test_dispatch_no_result(fx):
    raw = fx("search_v3_no_result.json")
    sd = SearchDispatch.model_validate(raw["result"])
    assert sd.scene == SearchScene.NO_RESULT


def test_dispatch_partial_match(fx):
    raw = fx("search_v3_partial_match.json")
    sd = SearchDispatch.model_validate(raw["result"])
    assert sd.scene == SearchScene.PARTIAL_MATCH
    # 候補ブランドが大量に返る
    assert len(sd.brand_vos) > 0


# ---------------------------------------------------------------------------
# SuggestGroup
# ---------------------------------------------------------------------------


def test_suggest_v2_groups(fx):
    raw = fx("suggest_v2_displ.json")
    groups = [SuggestGroup.model_validate(g) for g in raw["result"]]
    types = {g.type for g in groups}
    # Category / Manufacturer / Query のいずれか
    assert types <= {"Category", "Manufacturer", "Query", "MPN"}
    assert any(g.result_list for g in groups)


def test_suggest_v2_empty_result(fx):
    raw = fx("suggest_v2_empty.json")
    groups = raw["result"]
    assert groups == [] or groups is None


# ---------------------------------------------------------------------------
# PopularProduct
# ---------------------------------------------------------------------------


def test_popular_products(fx):
    raw = fx("home_popular.json")
    items = [PopularProduct.model_validate(p) for p in raw["result"]]
    assert len(items) >= 1
    for p in items:
        assert p.product_code
        assert p.brand_id > 0
