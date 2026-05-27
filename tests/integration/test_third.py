"""``ThirdPartyAPI`` のインテグレーション。"""
from __future__ import annotations

import json

import pytest

from lcsc.models import ProductListPageThird

from .conftest import MockRoute


def test_search_by_keyword(server, mocked_client, load):
    server.add(MockRoute("POST", "/ftps/wm/search/third",
                          json_body=load("third_search_displayport.json")))
    page = mocked_client.third.search("Displayport")
    assert isinstance(page, ProductListPageThird)
    assert page.total_count > 0
    assert len(page) >= 1


def test_search_passes_keyword_in_body(server, mocked_client, load):
    route = server.add(MockRoute("POST", "/ftps/wm/search/third",
                                  json_body=load("third_search_displayport.json")))
    mocked_client.third.search("Displayport", page=2, page_size=20,
                                sort_field="price", sort_type="desc")
    body = json.loads(route.calls[0].content)
    assert body["keyword"] == "Displayport"
    assert body["currentPage"] == 2
    assert body["pageSize"] == 20
    assert body["sortField"] == "price"
    assert body["sortType"] == "desc"


def test_search_rejects_invalid_sort(mocked_client):
    with pytest.raises(ValueError, match="sort_field"):
        mocked_client.third.search("x", sort_field="popularity")


def test_for_product_uses_product_code(server, mocked_client, load):
    route = server.add(MockRoute("POST", "/ftps/wm/search/third",
                                  json_body=load("third_for_product_c475897.json")))
    page = mocked_client.third.for_product("C475897")
    body = json.loads(route.calls[0].content)
    assert body["productCode"] == "C475897"
    assert body["from"] == "detail"
    assert isinstance(page, ProductListPageThird)


def test_has_stock_returns_bool(server, mocked_client, load):
    server.add(MockRoute("GET", "/ftps/wm/search/has/third/stock",
                          json_body=load("third_has_stock_c475897.json")))
    assert mocked_client.third.has_stock("C475897") is True


def test_has_stock_passes_param(server, mocked_client, load):
    route = server.add(MockRoute("GET", "/ftps/wm/search/has/third/stock",
                                  json_body={"code": 200, "msg": None,
                                             "result": False, "ok": True}))
    assert mocked_client.third.has_stock("C99999") is False
    assert route.calls[0].url.params.get("productCode") == "C99999"
