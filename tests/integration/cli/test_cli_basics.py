"""CLI 基本動作: --help / --version / agent-context / 全体例外マッピング。"""
from __future__ import annotations

import json

from lcsc import __version__


def test_help_lists_all_top_commands(invoke):
    res = invoke(["--help"])
    assert res.exit_code == 0
    out = res.stdout
    for noun in ["search", "suggest", "product", "category", "brand",
                 "third", "discount", "home", "datasheet", "profile",
                 "feedback", "agent-context"]:
        assert noun in out, f"missing {noun!r} in --help"


def test_version_prints_to_stdout(invoke):
    res = invoke(["--version"])
    assert res.exit_code == 0
    assert __version__ in res.stdout


def test_agent_context_emits_versioned_json(invoke):
    res = invoke(["agent-context"])
    assert res.exit_code == 0
    data = json.loads(res.stdout)
    assert data["schema_version"] == "1"
    assert data["library_version"] == __version__
    # 重要なメタを含む
    assert data["exit_codes"]
    assert data["profile"]
    assert data["deliver_schemes"]
    assert data["feedback"]
    # commands tree
    assert "search" in data["commands"]
    assert "datasheet" in data["commands"]
    assert "subcommands" in data["commands"]["datasheet"]
    # subcommand 1 つの形を確認
    ds_dl = data["commands"]["datasheet"]["subcommands"]["download"]
    assert ds_dl["kind"] == "command"
    assert any(p["name"] == "deliver" for p in ds_dl["params"])
