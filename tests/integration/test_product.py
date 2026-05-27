"""``ProductAPI`` のインテグレーション (list / param_groups / detail / HTML フォールバック)。"""
from __future__ import annotations

import json
import re

import pytest

from lcsc import LcscProductNotFound
from lcsc.models import ParamGroup, Product, ProductListPage

from .conftest import MockRoute


# ---------------------------------------------------------------------------
# product list
# ---------------------------------------------------------------------------


def test_list_returns_page(server, mocked_client, load):
    server.add(MockRoute("POST", "/ftps/wm/product/query/list",
                          json_body=load("product_list_cypd3120.json")))
    page = mocked_client.product.list(catalog_ids=[949], global_keyword="CYPD3120")
    assert isinstance(page, ProductListPage)
    assert page.total_row >= 1
    assert len(page) == len(page.data_list)
    assert all(isinstance(p, Product) for p in page)


def test_list_sends_correct_body(server, mocked_client, load):
    route = server.add(MockRoute("POST", "/ftps/wm/product/query/list",
                                  json_body=load("product_list_cypd3120.json")))
    mocked_client.product.list(
        catalog_ids=[949],
        global_keyword="CYPD3120",
        brand_ids=["199"],
        encap_values=["QFN-40-EP(6x6)"],
        param_map={"Type": ["Controller"]},
        in_stock=True,
        page=2, page_size=50,
    )
    body = json.loads(route.calls[0].content)
    assert body["catalogIdList"] == [949]
    assert body["globalKeyword"] == "CYPD3120"
    assert body["scene"] == "FULL_MATCH"  # globalKeyword あるので自動設定
    assert body["brandIdList"] == ["199"]
    assert body["encapValueList"] == ["QFN-40-EP(6x6)"]
    assert body["paramNameValueMap"] == {"Type": ["Controller"]}
    assert body["isStock"] is True
    assert body["currentPage"] == 2
    assert body["pageSize"] == 50


def test_list_with_sort_field(server, mocked_client, load):
    route = server.add(MockRoute("POST", "/ftps/wm/product/query/list",
                                  json_body=load("product_list_cypd3120.json")))
    mocked_client.product.list(catalog_ids=[949], sort_field="price", sort_type="asc")
    body = json.loads(route.calls[0].content)
    assert body["sortField"] == "price"
    assert body["sortType"] == "asc"


def test_list_rejects_pagesize_over_100(mocked_client):
    with pytest.raises(ValueError, match="page_size"):
        mocked_client.product.list(catalog_ids=[1], page_size=200)


def test_list_rejects_page_lt_1(mocked_client):
    with pytest.raises(ValueError, match="page"):
        mocked_client.product.list(catalog_ids=[1], page=0)


# ---------------------------------------------------------------------------
# iter_all
# ---------------------------------------------------------------------------


def test_iter_all_walks_pages(server, load):
    """``iter_all`` が複数ページを跨いで全要素を yield する。"""
    # 簡易: 同じレスポンスを毎ページ返す ⇒ pageRow * totalPage 件 yielded
    raw = load("product_list_cypd3120.json")
    # totalPage を 3 にして、3 回 yield されるようにする
    raw_p1 = json.loads(json.dumps(raw))
    raw_p1["result"]["totalPage"] = 3
    raw_p1["result"]["currPage"] = 1

    page_seq = [json.loads(json.dumps(raw_p1)) for _ in range(3)]
    for i, p in enumerate(page_seq, start=1):
        p["result"]["currPage"] = i

    call_count = [0]

    def handler_route(request):
        return True  # always match

    route = MockRoute("POST", "/ftps/wm/product/query/list",
                     json_body=page_seq[0])
    server.add(route)

    # custom: route.respond を順次差し替える
    orig_respond = route.respond
    def make_respond():
        import httpx
        idx = [0]
        def respond():
            i = idx[0]
            idx[0] += 1
            return httpx.Response(200, json=page_seq[i])
        return respond
    route.respond = make_respond()

    # 走らせる
    from .conftest import make_client
    c = make_client(server)
    try:
        items = list(c.product.iter_all(catalog_ids=[949], page_size=5))
    finally:
        c.close()
    # 3 ページ分の要素が yielded
    expected_total = len(raw["result"]["dataList"]) * 3
    assert len(items) == expected_total
    assert len(route.calls) == 3


# ---------------------------------------------------------------------------
# param_groups
# ---------------------------------------------------------------------------


def test_param_groups_returns_typed(server, mocked_client, load):
    server.add(MockRoute("POST", "/ftps/wm/product/query/param/group",
                          json_body=load("param_group_cat949.json")))
    pg = mocked_client.product.param_groups(catalog_ids=[949])
    assert isinstance(pg, ParamGroup)
    assert pg.total_count > 0
    assert len(pg.packages()) > 0
    assert len(pg.manufacturers()) > 0
    assert len(pg.packagings()) > 0
    assert len(pg.param_name_value_map) > 0


def test_param_groups_empty_response(server, mocked_client):
    server.add(MockRoute("POST", "/ftps/wm/product/query/param/group",
                          json_body={"code": 200, "msg": None,
                                     "result": {}, "ok": True}))
    pg = mocked_client.product.param_groups(catalog_ids=[949])
    assert pg.total_count == 0
    assert pg.packages() == []


# ---------------------------------------------------------------------------
# detail (JSON)
# ---------------------------------------------------------------------------


def test_detail_returns_product(server, mocked_client, load):
    server.add(MockRoute("GET", "/ftps/wm/product/detail",
                          json_body=load("product_detail_c475897.json")))
    p = mocked_client.product.detail("C475897", 482344)
    assert p.product_code == "C475897"
    assert p.product_model == "CYPD3120-40LQXI"
    assert p.brand_name_en == "Infineon/CYPRESS"
    assert p.pdf_url and "datasheet.lcsc.com" in p.pdf_url


def test_detail_sends_both_params(server, mocked_client, load):
    route = server.add(MockRoute("GET", "/ftps/wm/product/detail",
                                  json_body=load("product_detail_c475897.json")))
    mocked_client.product.detail("C475897", 482344)
    params = route.calls[0].url.params
    assert params.get("productCode") == "C475897"
    assert params.get("productId") == "482344"


def test_detail_not_found_raises(server, mocked_client, load):
    server.add(MockRoute("GET", "/ftps/wm/product/detail",
                          json_body=load("product_detail_not_found.json")))
    with pytest.raises(LcscProductNotFound):
        mocked_client.product.detail("NONEXIST", 0)


# ---------------------------------------------------------------------------
# detail_by_code (HTML フォールバック)
# ---------------------------------------------------------------------------


def _wrap_html(next_data: dict) -> str:
    """``__NEXT_DATA__`` を持つミニ HTML を生成。"""
    return (
        '<!doctype html><html><body>'
        f'<script id="__NEXT_DATA__" type="application/json">'
        f'{json.dumps(next_data)}</script>'
        '</body></html>'
    )


def test_detail_by_code_parses_next_data(server, mocked_client, load):
    raw = load("product_detail_c475897.json")
    web = raw["result"]
    html = _wrap_html({"props": {"pageProps": {"webData": web,
                                                 "overviewData": None}}})
    server.add(MockRoute(
        "GET", "https://www.lcsc.com/product-detail/C475897.html",
        text=html, headers={"content-type": "text/html"},
    ))
    p = mocked_client.product.detail_by_code("C475897")
    assert p.product_code == "C475897"


def test_detail_by_code_raises_on_data_is_null(server, mocked_client):
    html = _wrap_html({"props": {"pageProps": {"dataIsNull": True}}})
    server.add(MockRoute(
        "GET", "https://www.lcsc.com/product-detail/X.html",
        text=html, headers={"content-type": "text/html"},
    ))
    with pytest.raises(LcscProductNotFound):
        mocked_client.product.detail_by_code("X")


def test_overview_extracts_overview_data(server, mocked_client):
    html = _wrap_html({"props": {"pageProps": {
        "webData": {"productCode": "C", "productId": 1, "productModel": "X",
                    "brandId": 1, "brandNameEn": "B", "catalogId": 1},
        "overviewData": {"productNameEn": "X", "productFeaturesEn": "f"},
    }}})
    server.add(MockRoute(
        "GET", "https://www.lcsc.com/product-detail/C.html",
        text=html, headers={"content-type": "text/html"},
    ))
    ov = mocked_client.product.overview("C")
    assert ov["productNameEn"] == "X"
    assert ov["productFeaturesEn"] == "f"
