"""``HomeAPI`` のインテグレーション。"""
from __future__ import annotations

from lcsc.models import PopularProduct

from .conftest import MockRoute


def test_popular_products(server, mocked_client, load):
    server.add(MockRoute("GET", "/ftps/wm/home/popular/products",
                          json_body=load("home_popular.json")))
    items = mocked_client.home.popular_products()
    assert all(isinstance(p, PopularProduct) for p in items)
    assert len(items) >= 1


def test_recommend_state(server, mocked_client, load):
    server.add(MockRoute("GET", "/ftps/wm/home/index/recommend",
                          json_body=load("home_recommend.json")))
    state = mocked_client.home.recommend_state()
    assert isinstance(state, dict)
    # キーが存在 (内容は時期で変動)
    assert "isHot" in state or "isDealsOpen" in state


def test_currencies(server, mocked_client, load):
    server.add(MockRoute("GET", "/wmsc/home/currency/get",
                          json_body=load("currency_get.json")))
    curs = mocked_client.home.currencies()
    assert len(curs) >= 4
    codes = {c["currencyCode"] for c in curs}
    assert {"USD", "CNY", "EUR", "HKD"} <= codes


def test_languages(server, mocked_client, load):
    server.add(MockRoute("GET", "/wmsc/home/language/config",
                          json_body=load("language_config.json")))
    langs = mocked_client.home.languages()
    assert len(langs) >= 9
    codes = {l["lang"] for l in langs}
    assert "en" in codes


def test_country_data_version(server, mocked_client, load):
    server.add(MockRoute("GET", "/wmsc/country/data/version",
                          json_body=load("country_version.json")))
    ver = mocked_client.home.country_data_version()
    assert isinstance(ver, str)
    assert ver  # 何かしらの非空文字列
