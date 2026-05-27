"""ライブ CLI テスト。実 LCSC API を叩いて exit code / JSON 出力を検証。

``LCSC_LIVE_TEST=1`` のときだけ走る。
"""
from __future__ import annotations

import json
import os

import pytest
from typer.testing import CliRunner

from lcsc.cli import app
from lcsc.cli.exit_codes import EXIT_NOT_FOUND, EXIT_OK

pytestmark = pytest.mark.live


@pytest.fixture(scope="module")
def runner():
    return CliRunner()


@pytest.fixture(scope="module", autouse=True)
def _live_guard():
    if os.environ.get("LCSC_LIVE_TEST") != "1":
        pytest.skip("set LCSC_LIVE_TEST=1 to run live CLI tests")


def _invoke(runner, args):
    return runner.invoke(app, args, catch_exceptions=False)


class TestLiveCLISearch:
    def test_search_known_lcsc_code_returns_json(self, runner):
        r = _invoke(runner, ["--json", "search", "C475897"])
        assert r.exit_code == EXIT_OK
        d = json.loads(r.stdout)
        assert d["kind"] == "product"
        assert d["product"]["product_code"] == "C475897"

    def test_search_known_mpn_returns_product(self, runner):
        r = _invoke(runner, ["--json", "search", "CYPD3120-40LQXI"])
        assert r.exit_code == EXIT_OK
        d = json.loads(r.stdout)
        assert d["kind"] == "product"
        assert d["product"]["product_model"] == "CYPD3120-40LQXI"

    def test_search_brand_returns_brand_kind(self, runner):
        r = _invoke(runner, ["--json", "search", "YAGEO"])
        assert r.exit_code == EXIT_OK
        d = json.loads(r.stdout)
        assert d["kind"] == "brand"
        assert d["brand"]["brand_name_en"] == "YAGEO"

    def test_search_no_result_exits_zero(self, runner):
        r = _invoke(runner, ["--json", "search", "抵抗"])
        assert r.exit_code == EXIT_OK
        d = json.loads(r.stdout)
        assert d["kind"] == "empty"


class TestLiveCLIProduct:
    def test_product_get_by_code(self, runner):
        r = _invoke(runner, ["--json", "product", "get", "C475897"])
        assert r.exit_code == EXIT_OK
        d = json.loads(r.stdout)
        assert d["product_code"] == "C475897"

    def test_product_get_with_id(self, runner):
        # まずリストで productId を取って渡す
        r1 = _invoke(runner, ["--json", "product", "list", "--catalog", "949",
                              "--global-keyword", "CYPD3120", "--limit", "1"])
        assert r1.exit_code == EXIT_OK
        pid = json.loads(r1.stdout)["data_list"][0]["product_id"]
        r2 = _invoke(runner, ["--json", "product", "get", "C475897",
                              "--product-id", str(pid)])
        assert r2.exit_code == EXIT_OK

    def test_product_get_unknown_returns_exit_4(self, runner):
        r = _invoke(runner, ["product", "get", "C0_definitely_unreal_xx"])
        assert r.exit_code == EXIT_NOT_FOUND

    def test_product_filters_for_resistor(self, runner):
        r = _invoke(runner, ["--json", "product", "filters", "--catalog", "1199"])
        assert r.exit_code == EXIT_OK
        d = json.loads(r.stdout)
        assert d["total_count"] > 0
        assert len(d["package_options"]) > 0


class TestLiveCLISuggest:
    def test_suggest_v2_returns_groups(self, runner):
        r = _invoke(runner, ["--json", "suggest", "get", "Displ"])
        assert r.exit_code == EXIT_OK
        groups = json.loads(r.stdout)
        types = {g["type"] for g in groups}
        assert types <= {"Category", "Manufacturer", "Query", "MPN"}


class TestLiveCLICategoryBrand:
    def test_category_list_home(self, runner):
        r = _invoke(runner, ["--json", "category", "list"])
        assert r.exit_code == EXIT_OK
        tops = json.loads(r.stdout)
        assert len(tops) == 16

    def test_category_list_master(self, runner):
        r = _invoke(runner, ["--json", "category", "list", "--master"])
        assert r.exit_code == EXIT_OK
        tops = json.loads(r.stdout)
        assert len(tops) >= 40

    def test_brand_get_yageo(self, runner):
        r = _invoke(runner, ["--json", "brand", "get", "396"])
        assert r.exit_code == EXIT_OK
        b = json.loads(r.stdout)
        assert b["brand_name_en"] == "YAGEO"
        assert b["brand_level"] == "tai"


class TestLiveCLIDatasheet:
    def test_datasheet_download_to_file(self, runner, tmp_path):
        dst = tmp_path / "out.pdf"
        r = _invoke(runner, ["datasheet", "download", "C475897",
                             "--deliver", f"file:{dst}"])
        assert r.exit_code == EXIT_OK
        assert dst.exists()
        assert dst.read_bytes().startswith(b"%PDF")
        assert dst.stat().st_size > 100_000

    def test_datasheet_url_prints_url(self, runner):
        r = _invoke(runner, ["datasheet", "url", "C475897"])
        assert r.exit_code == EXIT_OK
        assert r.stdout.strip().startswith("https://datasheet.lcsc.com")


class TestLiveCLIAgentContext:
    def test_agent_context_emits_versioned_json(self, runner):
        r = _invoke(runner, ["agent-context"])
        assert r.exit_code == EXIT_OK
        d = json.loads(r.stdout)
        assert d["schema_version"] == "1"
        # 全 10 noun が commands に含まれる
        for noun in ["search", "suggest", "product", "category", "brand",
                     "third", "discount", "home", "datasheet", "profile",
                     "feedback"]:
            assert noun in d["commands"]
