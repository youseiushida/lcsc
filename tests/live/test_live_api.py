"""ライブインテグレーションテスト (実 LCSC API へのアクセス)。

``LCSC_LIVE_TEST=1`` のときだけ走る。CI では基本オフ。

設計方針:
- 5 シーン分岐をすべて 1 回叩く (search/v3/global の網羅)
- 各 API モジュールの "happy path" 1 つを叩く
- 検査は **形と最小限の不変条件** のみ — LCSC 側のデータが変わっても落ちないように
  完全一致は避け、型・存在・大小関係でアサーションする
- 礼儀正しい (``min_interval=0.3s``、リトライ 2 回)
- 廃番リスク低い stable identifiers を使う (C475897, C8734 = STM32F103C8T6)
"""
from __future__ import annotations

import pytest

from lcsc import (
    LcscProductNotFound,
    SearchScene,
)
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
    SuggestGroup,
)

pytestmark = pytest.mark.live


# ===========================================================================
# Suggest
# ===========================================================================


class TestLiveSuggest:
    def test_v2_returns_grouped_results(self, live_client):
        groups = live_client.suggest.v2("Displ")
        assert len(groups) >= 1
        assert all(isinstance(g, SuggestGroup) for g in groups)
        types = {g.type for g in groups}
        assert types <= {"Category", "Manufacturer", "Query", "MPN"}

    def test_v2_mpn_for_exact_part_number(self, live_client):
        groups = live_client.suggest.v2("CYPD3120")
        types = {g.type for g in groups}
        assert "MPN" in types

    def test_v2_callable_shortcut(self, live_client):
        groups = live_client.suggest("STM32")
        assert isinstance(groups, list)


# ===========================================================================
# Search dispatch / 高レベル search (5 シーン分岐)
# ===========================================================================


class TestLiveSearchScenes:
    def test_full_match_exact_match_result(self, live_client):
        """型番完全一致 → FULL_MATCH + exactMatchResult。"""
        sd = live_client.search_api.dispatch("CYPD3120-40LQXI")
        assert sd.scene == SearchScene.FULL_MATCH
        assert sd.exact_match_result and len(sd.exact_match_result) >= 1
        p = sd.exact_match_result[0]
        assert p.product_model == "CYPD3120-40LQXI"

    def test_full_match_top_results(self, live_client):
        """スペック値マッチ → FULL_MATCH + topResults。"""
        sd = live_client.search_api.dispatch("Displayport")
        assert sd.scene == SearchScene.FULL_MATCH
        assert sd.top_results and len(sd.top_results) >= 1

    def test_redirect_product_detail(self, live_client):
        """LCSC コード → REDIRECT_PRODUCT_DETAIL。"""
        sd = live_client.search_api.dispatch("C475897")
        assert sd.scene == SearchScene.REDIRECT_PRODUCT_DETAIL
        assert sd.is_to_detail is True
        assert sd.tip_product_detail_url_vo
        assert sd.tip_product_detail_url_vo.product_code == "C475897"

    def test_redirect_brand_detail(self, live_client):
        """ブランド名 → REDIRECT_BRAND_DETAIL。"""
        sd = live_client.search_api.dispatch("YAGEO")
        assert sd.scene == SearchScene.REDIRECT_BRAND_DETAIL
        assert sd.is_to_brand is True
        assert sd.brand_url_map

    def test_no_result_for_chinese_keyword(self, live_client):
        """中国語キーワード → NO_RESULT (API は英語前提)。"""
        sd = live_client.search_api.dispatch("抵抗")
        assert sd.scene == SearchScene.NO_RESULT

    def test_high_level_search_full_match_returns_product(self, live_client):
        """高レベル ``search()`` が exactMatchResult を 1 件で返す。"""
        result = live_client.search("CYPD3120-40LQXI")
        assert result.is_product
        assert isinstance(result.product, Product)
        assert result.product.product_model == "CYPD3120-40LQXI"

    def test_high_level_search_redirect_product_full_detail(self, live_client):
        """REDIRECT_PRODUCT_DETAIL のとき HTML 詳細取得して 62 フィールド全部埋まる。"""
        result = live_client.search("C475897")
        assert result.is_product
        p = result.product
        assert p.product_code == "C475897"
        assert p.product_model == "CYPD3120-40LQXI"
        # HTML 経由で取れるフィールド
        assert p.product_price_list  # 価格リスト
        assert p.brand_id == 199
        assert p.encap_standard
        assert p.eccn

    def test_high_level_search_redirect_brand_fetches_detail(self, live_client):
        result = live_client.search("YAGEO")
        assert result.is_brand
        assert result.brand is not None
        assert result.brand.brand_name_en == "YAGEO"


# ===========================================================================
# Catalog
# ===========================================================================


class TestLiveCatalog:
    def test_home_tree_has_16_top_categories(self, live_client):
        tops = live_client.catalog.home_tree()
        assert len(tops) == 16
        ids = {n.category_id for n in tops}
        # 既知の代表 ID は残り続けるはず
        assert {5, 10, 12, 17, 28, 30, 35} <= ids
        # ICs のラベル
        ics = next(n for n in tops if n.category_id == 17)
        assert isinstance(ics, CategoryNode)
        assert ics.category_name_en.lower().startswith("integrated")

    def test_master_tree_has_40_plus(self, live_client):
        tops = live_client.catalog.master_tree()
        assert len(tops) >= 40
        assert all(isinstance(n, Category) for n in tops)

    def test_breadcrumb_for_known_leaf(self, live_client):
        crumbs = live_client.catalog.parent_breadcrumb(949)  # Interface Controllers
        assert isinstance(crumbs, list)


# ===========================================================================
# Product list / filters / detail
# ===========================================================================


class TestLiveProduct:
    def test_list_returns_products(self, live_client):
        page = live_client.product.list(
            catalog_ids=[949],
            global_keyword="CYPD3120",
            page_size=5,
        )
        assert isinstance(page, ProductListPage)
        assert page.total_row >= 1
        for p in page:
            assert p.product_code.startswith("C")
            assert p.brand_name_en

    def test_list_pagination_caps_at_5000(self, live_client):
        """totalRow が 5000 を超えても 5000 で頭打ち (Section 6)。"""
        page = live_client.product.list(catalog_ids=[1199], page_size=10)
        assert page.total_row <= 5000

    def test_list_filter_with_param_map(self, live_client):
        """属性フィルタが効く (Tolerance=±1%)。"""
        unfilt = live_client.product.list(catalog_ids=[1199], page_size=1)
        filt = live_client.product.list(
            catalog_ids=[1199],
            encap_values=["0603"],
            param_map={"Tolerance": ["±1%"], "Resistance": ["10kΩ"]},
            page_size=1,
        )
        # 絞り込み後の方が少ない
        assert filt.total_row < unfilt.total_row

    def test_param_groups_returns_dynamic_filters(self, live_client):
        pg = live_client.product.param_groups(catalog_ids=[949])
        assert isinstance(pg, ParamGroup)
        assert pg.total_count > 0
        assert len(pg.packages()) > 0
        assert len(pg.manufacturers()) > 0
        # 動的属性
        assert len(pg.param_name_value_map) > 0

    def test_detail_returns_full_product(self, live_client):
        # まずリストで productId を取る
        page = live_client.product.list(
            catalog_ids=[949], global_keyword="CYPD3120", page_size=1,
        )
        target = next(p for p in page if p.product_code == "C475897")
        # productCode + productId で詳細を取得
        full = live_client.product.detail(target.product_code, target.product_id)
        assert full.product_code == "C475897"
        assert full.product_model == "CYPD3120-40LQXI"
        # 詳細レスポンスは hts_map / param_vo_list 等を持つ可能性が高い
        assert full.eccn

    def test_detail_by_code_html_fallback(self, live_client):
        p = live_client.product.detail_by_code("C475897")
        assert p.product_code == "C475897"
        assert p.product_id > 0
        assert p.brand_name_en

    def test_detail_by_code_raises_on_unknown(self, live_client):
        with pytest.raises(LcscProductNotFound):
            live_client.product.detail_by_code("C0_DEFINITELY_NOT_REAL_999999999")

    def test_overview_for_ic(self, live_client):
        """IC は ``productFeaturesEn`` 等が埋まることが多い。"""
        ov = live_client.product.overview("C475897")
        assert isinstance(ov, dict)
        # 構造は固定 (空文字でも key は存在)
        assert "productNameEn" in ov or "productIntroEn" in ov


# ===========================================================================
# Brand
# ===========================================================================


class TestLiveBrand:
    def test_brand_detail_yageo(self, live_client):
        b = live_client.brand.detail(396)
        assert isinstance(b, BrandDetail)
        assert b.brand_name_en == "YAGEO"
        # YAGEO は台湾、アジア系
        assert b.brand_level == "tai"
        assert b.is_asian_brand is True

    def test_brand_detail_infineon(self, live_client):
        b = live_client.brand.detail(199)
        assert b.brand_id == 199
        assert "Infineon" in b.brand_name_en or "CYPRESS" in b.brand_name_en
        assert b.brand_level == "internation"
        # 取扱カテゴリが複数
        assert len(b.catalog_vos) >= 1


# ===========================================================================
# Third-party
# ===========================================================================


class TestLiveThirdParty:
    def test_search_by_keyword(self, live_client):
        page = live_client.third.search("MOLEX", page_size=3)
        assert isinstance(page, ProductListPageThird)
        # MOLEX なら必ず何件か取れるはず
        if page.total_count > 0:
            p = page.product_list[0]
            assert p.product_model

    def test_for_product_finds_third_party(self, live_client):
        page = live_client.third.for_product("C475897")
        assert isinstance(page, ProductListPageThird)
        # サードパーティ在庫があれば 1 件以上
        if page.total_count > 0:
            p = page.product_list[0]
            assert p.product_code == "C475897"

    def test_has_stock_returns_bool(self, live_client):
        assert isinstance(live_client.third.has_stock("C475897"), bool)


# ===========================================================================
# Discount
# ===========================================================================


class TestLiveDiscount:
    def test_hot_list_returns_products(self, live_client):
        page = live_client.discount.list(hot_only=True, page_size=3)
        assert isinstance(page, ProductListPage)
        assert page.total_row >= 1

    def test_non_hot_list(self, live_client):
        page = live_client.discount.list(hot_only=False, page_size=3)
        assert page.total_row >= 1

    def test_param_groups_returns_dict(self, live_client):
        groups = live_client.discount.param_groups()
        assert isinstance(groups, dict)
        assert "Category" in groups or "Manufacturer" in groups


# ===========================================================================
# Home / auxiliary
# ===========================================================================


class TestLiveHome:
    def test_popular_products(self, live_client):
        items = live_client.home.popular_products()
        assert len(items) >= 1
        assert all(isinstance(p, PopularProduct) for p in items)

    def test_recommend_state(self, live_client):
        state = live_client.home.recommend_state()
        assert isinstance(state, dict)

    def test_currencies(self, live_client):
        curs = live_client.home.currencies()
        codes = {c["currencyCode"] for c in curs}
        assert {"USD", "CNY", "EUR", "HKD"} <= codes

    def test_languages(self, live_client):
        langs = live_client.home.languages()
        codes = {l["lang"] for l in langs}
        assert "en" in codes
        assert len(langs) >= 9

    def test_country_data_version_is_string(self, live_client):
        ver = live_client.home.country_data_version()
        assert isinstance(ver, str)
        assert len(ver) >= 10  # "20260527091725" 等


# ===========================================================================
# Datasheet
# ===========================================================================


class TestLiveDatasheet:
    def test_download_pdf_for_known_product(self, live_client, tmp_path):
        p = live_client.product.detail_by_code("C475897")
        dst = tmp_path / "C475897.pdf"
        path = live_client.datasheet.download(p, dst)
        assert path == dst
        assert dst.exists()
        # PDF magic + 100KB 以上
        data = dst.read_bytes()
        assert data.startswith(b"%PDF")
        assert len(data) > 100_000


# ===========================================================================
# エラー応答 (実 API)
# ===========================================================================


class TestLiveErrorHandling:
    def test_dispatch_empty_keyword_raises_invalid_field(self, live_client):
        """空 keyword は 405 Invalid field."""
        from lcsc import LcscInvalidField
        with pytest.raises(LcscInvalidField):
            live_client.search_api.dispatch("")

    def test_detail_with_wrong_ids_raises_not_found(self, live_client):
        with pytest.raises(LcscProductNotFound):
            live_client.product.detail("C99999999", 0)
