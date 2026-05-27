"""``SuggestAPI`` のインテグレーション (HTTP 境界モック)。"""
from __future__ import annotations

from lcsc.models import SuggestGroup

from .conftest import MockRoute


def test_v2_returns_typed_groups(server, mocked_client, load):
    server.add(MockRoute("GET", "/ftps/wm/search/v2/pre",
                          json_body=load("suggest_v2_displ.json")))
    groups = mocked_client.suggest.v2("Displ")
    assert all(isinstance(g, SuggestGroup) for g in groups)
    assert any(g.type == "Category" for g in groups)


def test_v2_callable_shortcut(server, mocked_client, load):
    server.add(MockRoute("GET", "/ftps/wm/search/v2/pre",
                          json_body=load("suggest_v2_displ.json")))
    groups = mocked_client.suggest("Displ")
    assert len(groups) >= 1


def test_v2_passes_keyword_param(server, mocked_client, load):
    route = server.add(MockRoute("GET", "/ftps/wm/search/v2/pre",
                                  json_body=load("suggest_v2_displ.json")))
    mocked_client.suggest.v2("CYPD3120")
    assert route.calls[0].url.params.get("keyword") == "CYPD3120"


def test_v2_empty_result_returns_empty_list(server, mocked_client, load):
    server.add(MockRoute("GET", "/ftps/wm/search/v2/pre",
                          json_body=load("suggest_v2_empty.json")))
    groups = mocked_client.suggest.v2("zzz")
    assert groups == []


def test_v1_returns_raw_dict(server, mocked_client, load):
    server.add(MockRoute("GET", "/ftps/wm/search/pre",
                          json_body=load("suggest_v1_stm32.json")))
    result = mocked_client.suggest.v1("STM32")
    # v1 はキー=タイプ, 値=文字列リスト
    assert isinstance(result, dict)
