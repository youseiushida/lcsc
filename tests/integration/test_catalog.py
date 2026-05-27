"""``CatalogAPI`` のインテグレーション。"""
from __future__ import annotations

from lcsc.models import Category, CategoryNode

from .conftest import MockRoute


def test_home_tree_returns_16_tops(server, mocked_client, load):
    server.add(MockRoute("GET", "/ftps/wm/home/category",
                          json_body=load("home_category_mini.json")))
    tops = mocked_client.catalog.home_tree()
    assert len(tops) == 16
    assert all(isinstance(n, CategoryNode) for n in tops)
    # トップは parent_id 無し
    assert all(n.parent_id is None for n in tops)
    # 内部 ID は CategoryNode.category_id
    ids = {n.category_id for n in tops}
    # 既知の代表 ID
    assert 17 in ids  # Integrated Circuits (ICs)
    assert 30 in ids  # Passives


def test_master_tree_returns_40_plus(server, mocked_client, load):
    server.add(MockRoute("GET", "/ftps/wm/product/category/tree",
                          json_body=load("category_tree_mini.json")))
    tops = mocked_client.catalog.master_tree()
    assert len(tops) >= 40
    assert all(isinstance(n, Category) for n in tops)
    # マスターには Office Supplies 等のホーム外も
    names = {n.category_name_en for n in tops}
    assert "Office Supplies" in names or "Cleaning & Janitorial" in names


def test_breadcrumb_returns_list(server, mocked_client, load):
    server.add(MockRoute("GET", "/ftps/wm/product/category/all/parent/level",
                          json_body=load("category_breadcrumb.json")))
    crumbs = mocked_client.catalog.parent_breadcrumb(949)
    assert isinstance(crumbs, list)
    assert all("categoryNameEn" in c for c in crumbs)


def test_breadcrumb_sends_catalog_id_param(server, mocked_client, load):
    route = server.add(MockRoute("GET", "/ftps/wm/product/category/all/parent/level",
                                  json_body=load("category_breadcrumb.json")))
    mocked_client.catalog.parent_breadcrumb(949)
    assert route.calls[0].url.params.get("catalogId") == "949"
