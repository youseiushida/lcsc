"""CLI インテグレーション用フィクスチャ。

CliRunner 経由で実 Typer app を叩く。HTTP 境界だけ httpx.MockTransport で差し替え、
LcscClient は本物を使う (Detroit 学派)。
"""
from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from typer.testing import CliRunner

import lcsc.client as client_mod
from lcsc import LcscClient
from lcsc.cli import app
from tests.integration.conftest import MockServer

FIXTURES = Path(__file__).parent.parent.parent / "fixtures"


def _load(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.fixture
def load():
    return _load


@pytest.fixture
def server():
    return MockServer()


@pytest.fixture
def runner(server, tmp_path, monkeypatch):
    """``CliRunner`` + 全 HTTP を MockTransport にルーティング。

    profiles.json と feedback.jsonl は ``tmp_path`` に隔離して、テストが
    開発者のホームに副作用を残さないようにする。
    """
    # CLI が作る LcscClient を MockTransport 注入版に差し替える
    original_init = LcscClient.__init__

    def patched_init(self, *args, http_client=None, **kwargs):
        if http_client is None:
            transport = httpx.MockTransport(server)
            http_client = httpx.Client(
                transport=transport,
                follow_redirects=True,
                headers={
                    "accept": "application/json, text/plain, */*",
                    "accept-language": "en",
                    "content-type": "application/json;charset=UTF-8",
                    "origin": "https://www.lcsc.com",
                    "referer": "https://www.lcsc.com/",
                    "user-agent": "Mozilla/5.0 Chrome/148",
                },
            )
        original_init(self, *args, http_client=http_client, **kwargs)

    monkeypatch.setattr(LcscClient, "__init__", patched_init)

    # profile / feedback ファイルを隔離 (実装側で都度 env を読むので reload 不要)
    monkeypatch.setenv("LCSC_PROFILE_FILE", str(tmp_path / "profiles.json"))
    monkeypatch.setenv("LCSC_FEEDBACK_FILE", str(tmp_path / "feedback.jsonl"))

    # Typer 0.26+ では mix_stderr の指定がデフォルト分離なので不要
    return CliRunner()


@pytest.fixture
def invoke(runner):
    """``invoke(["search", "C475897"])`` で実行、結果を返すヘルパ。"""
    def _invoke(args, input=None):
        return runner.invoke(app, args, input=input, catch_exceptions=False)
    return _invoke
