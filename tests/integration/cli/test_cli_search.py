"""``lcsc search`` シーン分岐 (CLI 層)。"""
from __future__ import annotations

import json

from tests.integration.conftest import MockRoute


def test_search_full_match_exact_json(server, invoke, load):
    server.add(MockRoute("POST", "/ftps/wm/search/v3/global",
                          json_body=load("search_v3_full_match.json")))
    res = invoke(["--json", "search", "CYPD3120-40LQXI"])
    assert res.exit_code == 0
    d = json.loads(res.stdout)
    assert d["kind"] == "product"
    assert d["scene"] == "FULL_MATCH"
    assert d["product"]["product_model"] == "CYPD3120-40LQXI"


def test_search_redirect_product_fetches_html_detail(server, invoke, load):
    server.add(MockRoute("POST", "/ftps/wm/search/v3/global",
                          json_body=load("search_v3_redirect_product.json")))
    web = load("product_detail_c475897.json")["result"]
    html = (
        '<html><script id="__NEXT_DATA__" type="application/json">'
        + json.dumps({"props": {"pageProps":
                                  {"webData": web, "overviewData": None}}})
        + '</script></html>'
    )
    server.add(MockRoute(
        "GET", "https://www.lcsc.com/product-detail/C475897.html",
        text=html, headers={"content-type": "text/html"},
    ))
    res = invoke(["--json", "search", "C475897"])
    assert res.exit_code == 0
    d = json.loads(res.stdout)
    assert d["kind"] == "product"
    assert d["product"]["product_code"] == "C475897"


def test_search_redirect_product_no_detail_flag(server, invoke, load):
    """``--no-detail`` で HTML を取りに行かない。"""
    server.add(MockRoute("POST", "/ftps/wm/search/v3/global",
                          json_body=load("search_v3_redirect_product.json")))
    res = invoke(["--json", "search", "C475897", "--no-detail"])
    assert res.exit_code == 0
    d = json.loads(res.stdout)
    assert d["product"]["product_code"] == "C475897"
    # detail 取らないので product_price_list は空
    assert d["product"]["product_price_list"] == []


def test_search_no_result_exits_zero(server, invoke, load):
    server.add(MockRoute("POST", "/ftps/wm/search/v3/global",
                          json_body=load("search_v3_no_result.json")))
    res = invoke(["--json", "search", "抵抗"])
    # NO_RESULT は失敗ではないので exit 0
    assert res.exit_code == 0
    d = json.loads(res.stdout)
    assert d["kind"] == "empty"
    assert d["scene"] == "NO_RESULT"


def test_search_human_output_uses_table(server, invoke, load):
    server.add(MockRoute("POST", "/ftps/wm/search/v3/global",
                          json_body=load("search_v3_full_match.json")))
    res = invoke(["search", "CYPD3120-40LQXI"])
    assert res.exit_code == 0
    assert "C475897" in res.stdout
    # scene 情報は stderr (進捗情報)
    assert "FULL_MATCH" in res.stderr
