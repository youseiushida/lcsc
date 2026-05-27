"""Trevin の 10 原則準拠を CLI 全体で検証。"""
from __future__ import annotations

import json

import pytest

from lcsc.cli.exit_codes import (
    EXIT_INVALID_FIELD,
    EXIT_NOT_FOUND,
    EXIT_WAF,
)
from tests.integration.conftest import MockRoute


# ===========================================================================
# 原則 2: Structured output (stdout = data, stderr = diagnostics)
# ===========================================================================


def test_json_output_goes_to_stdout(server, invoke, load):
    server.add(MockRoute("GET", "/ftps/wm/home/popular/products",
                          json_body=load("home_popular.json")))
    res = invoke(["--json", "home", "popular"])
    assert res.exit_code == 0
    # stdout は parseable JSON
    parsed = json.loads(res.stdout)
    assert isinstance(parsed, list)
    # stderr に余計な情報は無い (--quiet なくても進捗だけ)
    assert "{" not in res.stderr or res.stderr.strip() == ""


def test_errors_go_to_stderr(server, invoke):
    # 何もモックしないので /ftps/wm/home/popular/products は MockServer の
    # default 404 が返り、HTTP error として stderr に書かれる
    res = invoke(["home", "popular"])
    assert res.exit_code != 0
    assert "error:" in res.stderr
    # stdout には何も出ない
    assert "{" not in res.stdout


# ===========================================================================
# 原則 3: Errors that teach, and enumerate
# ===========================================================================


def test_invalid_sort_field_enumerates_valid_values(server, invoke, load):
    server.add(MockRoute("POST", "/ftps/wm/product/query/list",
                          json_body=load("product_list_cypd3120.json")))
    res = invoke([
        "product", "list", "--catalog", "949",
        "--sort-field", "popularity",  # 無効
    ])
    assert res.exit_code != 0
    assert "must be one of" in res.stderr
    # 有効値が列挙されている
    for valid in ["price", "stock", "brand", "model",
                  "encapStandard", "productArrange"]:
        assert valid in res.stderr


def test_invalid_third_sort_field_enumerates(server, invoke, load):
    res = invoke([
        "third", "search", "Displayport",
        "--sort-field", "popularity",
    ])
    assert res.exit_code != 0
    assert "must be one of" in res.stderr


def test_invalid_deliver_scheme_enumerates(server, invoke):
    res = invoke([
        "datasheet", "download", "C475897",
        "--deliver", "s3:bucket/key",
    ])
    assert res.exit_code != 0
    # 有効値を出している
    out = res.stderr
    assert "stdout" in out
    assert "file:<path>" in out
    assert "webhook:<url>" in out


# ===========================================================================
# 原則 5: Bounded responses
# ===========================================================================


def test_product_list_has_default_limit_below_max(server, invoke, load):
    """pageSize default は 20 (max 100 だが default はもっと小さい)。"""
    raw = load("product_list_cypd3120.json")
    # totalRow を大きくして truncation hint が出るようにする
    raw["result"]["totalRow"] = 5000
    raw["result"]["totalPage"] = 250
    server.add(MockRoute("POST", "/ftps/wm/product/query/list", json_body=raw))
    res = invoke(["product", "list", "--catalog", "949"])
    assert res.exit_code == 0
    # 5000 totalRow に対して --limit 20 → truncation hint が stderr
    assert "showing" in res.stderr.lower() or "limit" in res.stderr.lower()


def test_product_list_rejects_pagesize_over_100(server, invoke):
    res = invoke([
        "product", "list", "--catalog", "949",
        "--limit", "200",
    ])
    assert res.exit_code != 0


# ===========================================================================
# 原則 9: Persistent identity (profile)
# ===========================================================================


def test_profile_save_and_load(invoke, server, load):
    # 保存
    r1 = invoke(["profile", "save", "kicad", "--catalog", "17", "--in-stock"])
    assert r1.exit_code == 0

    # list で出てくる
    r2 = invoke(["--json", "profile", "list"])
    assert r2.exit_code == 0
    d = json.loads(r2.stdout)
    assert "kicad" in d["profiles"]
    assert d["profiles"]["kicad"]["catalog_ids"] == [17]
    assert d["profiles"]["kicad"]["in_stock"] is True


def test_profile_save_nothing_errors(invoke):
    res = invoke(["profile", "save", "x"])
    assert res.exit_code != 0
    assert "nothing to save" in res.stderr.lower()


def test_profile_save_with_unknown_field_via_api(tmp_path):
    """直接 ProfileStore の API でも unknown field を弾く (CLI flag は限定的)。"""
    from lcsc.cli.profile import ProfileStore
    s = ProfileStore()
    with pytest.raises(ValueError, match="unknown profile field"):
        s.set_fields("x", {"asdf": 1})


def test_profile_delete_requires_force(invoke):
    invoke(["profile", "save", "tmp", "--in-stock"])
    res = invoke(["profile", "delete", "tmp"])
    assert res.exit_code != 0
    assert "without --force" in res.stderr
    res2 = invoke(["profile", "delete", "tmp", "--force"])
    assert res2.exit_code == 0


# ===========================================================================
# 原則 10: Two-way I/O (--deliver / feedback)
# ===========================================================================


def test_datasheet_download_file(server, invoke, load, tmp_path):
    # detail (HTML) + PDF をモック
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
    server.add(MockRoute(
        "GET", "https://datasheet.lcsc.com/datasheet/pdf/"
        "84794a12d4f4993a790a768670f430d8.pdf",
        content=b"%PDF-1.4\n...\n%%EOF\n",
        headers={"content-type": "application/pdf"},
    ))
    dst = tmp_path / "out.pdf"
    res = invoke([
        "datasheet", "download", "C475897",
        "--deliver", f"file:{dst}",
    ])
    assert res.exit_code == 0
    assert dst.exists()
    assert dst.read_bytes().startswith(b"%PDF")


def test_datasheet_download_refuses_overwrite_without_force(
    server, invoke, load, tmp_path,
):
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
    server.add(MockRoute(
        "GET", "https://datasheet.lcsc.com/datasheet/pdf/"
        "84794a12d4f4993a790a768670f430d8.pdf",
        content=b"%PDF-x\n",
        headers={"content-type": "application/pdf"},
    ))
    dst = tmp_path / "out.pdf"
    dst.write_bytes(b"existing")

    res = invoke([
        "datasheet", "download", "C475897",
        "--deliver", f"file:{dst}",
    ])
    assert res.exit_code == EXIT_INVALID_FIELD
    assert "use --force" in res.stderr

    # --force で通る
    res2 = invoke([
        "datasheet", "download", "C475897",
        "--deliver", f"file:{dst}",
        "--force",
    ])
    assert res2.exit_code == 0
    assert dst.read_bytes().startswith(b"%PDF")


def test_feedback_send_and_list(invoke):
    r1 = invoke(["feedback", "send", "schema drift in product detail",
                 "-t", "schema-drift"])
    assert r1.exit_code == 0

    r2 = invoke(["--json", "feedback", "list"])
    assert r2.exit_code == 0
    items = json.loads(r2.stdout)
    assert len(items) == 1
    assert items[0]["message"] == "schema drift in product detail"
    assert "schema-drift" in items[0]["tags"]


def test_feedback_clear_requires_force(invoke):
    invoke(["feedback", "send", "hi"])
    res = invoke(["feedback", "clear"])
    assert res.exit_code != 0
    res2 = invoke(["feedback", "clear", "--force"])
    assert res2.exit_code == 0


# ===========================================================================
# 原則 1: Non-interactive (TTY 検出)
# ===========================================================================


def test_no_interactive_prompts_in_destructive_commands(invoke):
    """profile delete は --force だけで bypass、対話 prompt は無し。"""
    invoke(["profile", "save", "delme", "--in-stock"])
    # input なしで通るはず
    res = invoke(["profile", "delete", "delme", "--force"])
    assert res.exit_code == 0


# ===========================================================================
# Exit code taxonomy
# ===========================================================================


def test_product_not_found_returns_exit_4(server, invoke, load):
    server.add(MockRoute("GET", "/ftps/wm/product/detail",
                          json_body=load("product_detail_not_found.json")))
    res = invoke(["product", "get", "NONEXIST", "--product-id", "0"])
    assert res.exit_code == EXIT_NOT_FOUND


def test_waf_blocked_returns_exit_23(server, invoke):
    server.add(MockRoute(
        "GET", "/ftps/wm/search/v2/pre",
        status_code=403,
        text="<html>403</html>",
    ))
    res = invoke(["suggest", "get", "<script>"])
    assert res.exit_code == EXIT_WAF
