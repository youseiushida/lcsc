"""``SearchAPI`` のシナリオ分岐インテグレーション。

5 シーン (FULL_MATCH, REDIRECT_PRODUCT_DETAIL, REDIRECT_BRAND_DETAIL, PARTIAL_MATCH,
NO_RESULT) を高レベル ``search()`` がどう分岐するかを境界モックで検証。
"""
from __future__ import annotations

import json

from lcsc import SearchScene
from lcsc.models import Product, ProductListPage, SearchDispatch

from .conftest import MockRoute


# ---------------------------------------------------------------------------
# dispatch 単独
# ---------------------------------------------------------------------------


def test_dispatch_full_match(server, mocked_client, load):
    server.add(MockRoute("POST", "/ftps/wm/search/v3/global",
                          json_body=load("search_v3_full_match.json")))
    sd = mocked_client.search_api.dispatch("CYPD3120-40LQXI")
    assert isinstance(sd, SearchDispatch)
    assert sd.scene == SearchScene.FULL_MATCH
    assert sd.exact_match_result and len(sd.exact_match_result) >= 1


def test_dispatch_sends_correct_body(server, mocked_client, load):
    route = server.add(MockRoute("POST", "/ftps/wm/search/v3/global",
                                  json_body=load("search_v3_full_match.json")))
    mocked_client.search_api.dispatch(
        "STM32",
        second_keyword="10MHz",
        brand_ids=["100"],
        catalog_ids=[17],
        in_stock=True, asian_brand=True,
        deals_only=True, environment_only=True,
    )
    body = json.loads(route.calls[0].content)
    assert body["keyword"] == "STM32"
    assert body["secondKeyword"] == "10MHz"
    assert body["brandIdList"] == ["100"]
    assert body["catalogIdList"] == [17]
    assert body["isStock"] is True
    assert body["isAsianBrand"] is True
    assert body["isDeals"] is True
    assert body["isEnvironment"] is True


# ---------------------------------------------------------------------------
# 高レベル search() の分岐
# ---------------------------------------------------------------------------


def test_search_full_match_exact_returns_product(server, mocked_client, load):
    """FULL_MATCH + exactMatchResult のとき 1 件で確定する (1 API call)。"""
    server.add(MockRoute("POST", "/ftps/wm/search/v3/global",
                          json_body=load("search_v3_full_match.json")))
    result = mocked_client.search("CYPD3120-40LQXI")
    assert result.kind == "product"
    assert result.scene == SearchScene.FULL_MATCH
    assert isinstance(result.product, Product)
    assert result.product.product_model == "CYPD3120-40LQXI"


def test_search_full_match_topresults_returns_list(server, mocked_client, load):
    """FULL_MATCH + topResults + exactMatchResult なし → list 取得 (2 API calls)。"""
    server.add(MockRoute("POST", "/ftps/wm/search/v3/global",
                          json_body=load("search_v3_full_match_topresults.json")))
    server.add(MockRoute("POST", "/ftps/wm/product/query/list",
                          json_body=load("product_list_cypd3120.json")))
    result = mocked_client.search("Displayport")
    assert result.kind == "product_list"
    assert result.scene == SearchScene.FULL_MATCH
    assert isinstance(result.product_list, ProductListPage)
    assert result.catalog_id is not None
    # 2 calls 実施
    assert len(server.history) == 2


def test_search_redirect_product_fetches_detail(server, mocked_client, load):
    """REDIRECT_PRODUCT_DETAIL のとき productCode で HTML 詳細取得。"""
    server.add(MockRoute("POST", "/ftps/wm/search/v3/global",
                          json_body=load("search_v3_redirect_product.json")))
    raw_detail = load("product_detail_c475897.json")
    html = (
        '<html><script id="__NEXT_DATA__" type="application/json">'
        + json.dumps({"props": {"pageProps": {
            "webData": raw_detail["result"], "overviewData": None,
        }}})
        + '</script></html>'
    )
    server.add(MockRoute(
        "GET", "https://www.lcsc.com/product-detail/C475897.html",
        text=html, headers={"content-type": "text/html"},
    ))
    result = mocked_client.search("C475897")
    assert result.kind == "product"
    assert result.scene == SearchScene.REDIRECT_PRODUCT_DETAIL
    assert result.product.product_code == "C475897"
    assert result.product.product_model == "CYPD3120-40LQXI"


def test_search_redirect_product_skip_detail(server, mocked_client, load):
    """``fetch_full_detail=False`` で詳細取得をスキップしても基本フィールドは埋まる。"""
    server.add(MockRoute("POST", "/ftps/wm/search/v3/global",
                          json_body=load("search_v3_redirect_product.json")))
    result = mocked_client.search("C475897", fetch_full_detail=False)
    assert result.kind == "product"
    assert result.product.product_code == "C475897"
    # 詳細を取らないので product_id=0 / 価格情報なし
    assert result.product.product_id == 0
    assert result.product.product_price_list == []


def test_search_redirect_brand(server, mocked_client, load):
    """REDIRECT_BRAND_DETAIL → brand/detail/{id} を取得。"""
    server.add(MockRoute("POST", "/ftps/wm/search/v3/global",
                          json_body=load("search_v3_redirect_brand.json")))
    yageo_id = load("search_v3_redirect_brand.json")["result"]["brandUrlMap"]["brandId"]
    server.add(MockRoute(
        "GET", f"/ftps/wm/product/brand/detail/{yageo_id}",
        json_body=load("brand_detail_yageo.json"),
    ))
    result = mocked_client.search("YAGEO")
    assert result.kind == "brand"
    assert result.scene == SearchScene.REDIRECT_BRAND_DETAIL
    assert result.brand is not None
    assert result.brand.brand_name_en == "YAGEO"


def test_search_partial_match(server, mocked_client, load):
    """PARTIAL_MATCH のとき candidate_brands を返す。"""
    server.add(MockRoute("POST", "/ftps/wm/search/v3/global",
                          json_body=load("search_v3_partial_match.json")))
    result = mocked_client.search("\n\t\rmcu")
    assert result.kind == "partial"
    assert result.scene == SearchScene.PARTIAL_MATCH
    assert len(result.candidate_brands) > 0


def test_search_no_result(server, mocked_client, load):
    """NO_RESULT のとき kind=empty。"""
    server.add(MockRoute("POST", "/ftps/wm/search/v3/global",
                          json_body=load("search_v3_no_result.json")))
    result = mocked_client.search("抵抗")
    assert result.kind == "empty"
    assert result.scene == SearchScene.NO_RESULT
    assert result.is_empty


def test_search_result_predicates(server, mocked_client, load):
    """SearchResult のショートカットプロパティ。"""
    server.add(MockRoute("POST", "/ftps/wm/search/v3/global",
                          json_body=load("search_v3_full_match.json")))
    r = mocked_client.search("CYPD3120-40LQXI")
    assert r.is_product is True
    assert r.is_product_list is False
    assert r.is_brand is False
    assert r.is_empty is False
