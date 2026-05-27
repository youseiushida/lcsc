"""``BrandAPI`` のインテグレーション。"""
from __future__ import annotations

from lcsc.models import BrandDetail

from .conftest import MockRoute


def test_brand_detail_infineon(server, mocked_client, load):
    server.add(MockRoute("GET", "/ftps/wm/product/brand/detail/199",
                          json_body=load("brand_detail_infineon.json")))
    b = mocked_client.brand.detail(199)
    assert isinstance(b, BrandDetail)
    assert b.brand_id == 199
    assert "Infineon" in b.brand_name_en or "CYPRESS" in b.brand_name_en
    assert b.brand_image_url and "manufacturer/199" in b.brand_image_url


def test_brand_detail_yageo_is_taiwan_asian(server, mocked_client, load):
    server.add(MockRoute("GET", "/ftps/wm/product/brand/detail/396",
                          json_body=load("brand_detail_yageo.json")))
    b = mocked_client.brand.detail(396)
    assert b.brand_level == "tai"
    assert b.is_asian_brand is True
    assert b.brand_id == 396


def test_brand_detail_ti(server, mocked_client, load):
    server.add(MockRoute("GET", "/ftps/wm/product/brand/detail/100",
                          json_body=load("brand_detail_ti.json")))
    b = mocked_client.brand.detail(100)
    assert b.brand_level == "internation"
    # TI は大量のカテゴリを扱う
    assert len(b.catalog_vos) >= 3
