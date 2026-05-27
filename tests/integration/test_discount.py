"""``DiscountAPI`` のインテグレーション。"""
from __future__ import annotations

import json

from lcsc.models import ProductListPage

from .conftest import MockRoute


def test_discount_list_hot(server, mocked_client, load):
    server.add(MockRoute("POST", "/ftps/wm/discount/product/search/list",
                          json_body=load("discount_hot_list.json")))
    page = mocked_client.discount.list(hot_only=True)
    assert isinstance(page, ProductListPage)
    assert page.total_row > 0


def test_discount_list_passes_is_hot(server, mocked_client, load):
    route = server.add(MockRoute("POST", "/ftps/wm/discount/product/search/list",
                                  json_body=load("discount_hot_list.json")))
    mocked_client.discount.list(hot_only=True, page_size=3)
    body = json.loads(route.calls[0].content)
    assert body["isHot"] == 1
    assert body["pageSize"] == 3


def test_discount_list_non_hot(server, mocked_client, load):
    route = server.add(MockRoute("POST", "/ftps/wm/discount/product/search/list",
                                  json_body=load("discount_hot_list.json")))
    mocked_client.discount.list(hot_only=False)
    body = json.loads(route.calls[0].content)
    assert body["isHot"] == 0


def test_discount_list_catalog_filter(server, mocked_client, load):
    route = server.add(MockRoute("POST", "/ftps/wm/discount/product/search/list",
                                  json_body=load("discount_hot_list.json")))
    mocked_client.discount.list(catalog_ids=[17, 30])
    body = json.loads(route.calls[0].content)
    assert body["catalogIdList"] == [17, 30]


def test_discount_param_groups(server, mocked_client, load):
    server.add(MockRoute("POST", "/ftps/wm/discount/product/search/param/group",
                          json_body=load("discount_param_group.json")))
    res = mocked_client.discount.param_groups()
    assert isinstance(res, dict)
    assert "Category" in res
    assert "Manufacturer" in res
