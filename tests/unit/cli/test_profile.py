"""``lcsc.cli.profile`` ProfileStore ファイル永続化テスト。"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from lcsc.cli.profile import PROFILE_FIELDS, Profile, ProfileStore


def test_load_returns_empty_when_missing(tmp_path):
    store = ProfileStore.load(tmp_path / "missing.json")
    assert store.active == "default"
    assert store.profiles == {}


def test_save_and_reload_roundtrip(tmp_path):
    path = tmp_path / "p.json"
    store = ProfileStore(active="kicad")
    store.set_fields("kicad", {"currency": "USD", "catalog_ids": [17, 30]})
    store.set_fields("hobby", {"in_stock": True})
    store.save(path)

    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["version"] == 1
    assert raw["active"] == "kicad"
    assert raw["profiles"]["kicad"]["currency"] == "USD"
    assert raw["profiles"]["kicad"]["catalog_ids"] == [17, 30]

    reloaded = ProfileStore.load(path)
    assert reloaded.active == "kicad"
    assert reloaded.get("kicad").data["currency"] == "USD"


def test_set_fields_rejects_unknown_key(tmp_path):
    store = ProfileStore()
    with pytest.raises(ValueError, match="unknown profile field"):
        store.set_fields("default", {"bogus_key": 1})


def test_set_fields_none_removes_key():
    store = ProfileStore()
    store.set_fields("p", {"currency": "USD"})
    store.set_fields("p", {"currency": None})
    assert "currency" not in store.profiles["p"]


def test_get_default_when_name_none():
    store = ProfileStore(active="active1")
    store.profiles["active1"] = {"in_stock": True}
    p = store.get(None)
    assert p.name == "active1"
    assert p.data["in_stock"] is True


def test_delete_clears_active(tmp_path):
    store = ProfileStore(active="x")
    store.set_fields("x", {"in_stock": True})
    assert store.delete("x") is True
    assert "x" not in store.profiles
    assert store.active == "default"


def test_delete_unknown_returns_false():
    store = ProfileStore()
    assert store.delete("nope") is False


def test_all_fields_have_metadata():
    """PROFILE_FIELDS 全エントリに type/description があること。"""
    for name, meta in PROFILE_FIELDS.items():
        assert "type" in meta, name
        assert "description" in meta, name
