"""共通フィクスチャ。テストピラミッド (Detroit/Classicist 学派) の各層で再利用する。

層分け:
- ``tests/unit/``        — 純粋関数 + データモデル。collaborator 無し、ネットワーク無し、モック無し
- ``tests/integration/`` — 実 client + 実モデル + ``respx`` で HTTP 境界だけモック
- ``tests/live/``        — ``LCSC_LIVE_TEST=1`` のとき実 API を叩く (デフォルト skip)

Detroit 学派の方針:
- 内部 collaborator (models, errors, utils) は本物を使う (mock しない)
- 外部システム (HTTP, ファイル IO) のみ境界モック (respx) で代替
- アサーションは state 中心 (戻り値・モデルの中身)、call-count や spy は最小限
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest

from lcsc import LcscClient

FIXTURES = Path(__file__).parent / "fixtures"


# ---------------------------------------------------------------------------
# Fixture loader
# ---------------------------------------------------------------------------


def load_fixture(name: str) -> Any:
    """``tests/fixtures/{name}`` を JSON として読み込む。"""
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.fixture
def fx():
    """``fx("name.json")`` で使えるローダー (test 関数ごとに新規呼び出し)。"""
    return load_fixture


# ---------------------------------------------------------------------------
# Client fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def client():
    """ユニット/インテグレーションテスト用クライアント。

    Detroit 風: client は本物の httpx を持つ。HTTP 境界は respx 等でモックする。
    """
    c = LcscClient(min_interval=0.0, max_retries=0)
    try:
        yield c
    finally:
        c.close()


# ---------------------------------------------------------------------------
# Live test gate
# ---------------------------------------------------------------------------


@pytest.fixture(scope="session")
def live_enabled() -> bool:
    """``LCSC_LIVE_TEST=1`` の場合のみ True。"""
    return os.environ.get("LCSC_LIVE_TEST") == "1"


@pytest.fixture
def live_client(live_enabled):
    """ライブテスト専用クライアント (本物の LCSC を叩く)。

    ``LCSC_LIVE_TEST=1`` 未設定なら ``skip``。レート制限と簡易リトライを入れた礼儀正しい設定。
    """
    if not live_enabled:
        pytest.skip("set LCSC_LIVE_TEST=1 to run live integration tests")
    c = LcscClient(min_interval=0.3, max_retries=2)
    try:
        yield c
    finally:
        c.close()


# ---------------------------------------------------------------------------
# Pytest markers
# ---------------------------------------------------------------------------


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers",
                            "live: tests requiring LCSC_LIVE_TEST=1 (real network)")
