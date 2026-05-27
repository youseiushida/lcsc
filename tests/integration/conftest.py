"""Integration テスト共通: respx で HTTP 境界をモックするヘルパ。

Detroit 学派: 実 ``LcscClient`` + 実 ``httpx.Client`` + 実 model = 本物の collaborator。
``httpx.MockTransport`` を使って外部 HTTP のみ差し替える。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from lcsc import LcscClient

FIXTURES = Path(__file__).parent.parent / "fixtures"


def _load(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class MockRoute:
    """1 つの URL→レスポンス のマッピングを記述するヘルパ。"""

    def __init__(self, method: str, path: str, *,
                 status_code: int = 200,
                 json_body: Any = None,
                 text: str | None = None,
                 content: bytes | None = None,
                 headers: dict[str, str] | None = None) -> None:
        self.method = method.upper()
        self.path = path
        self.status_code = status_code
        self.json_body = json_body
        self.text = text
        self.content = content
        self.headers = headers or {}
        self.calls: list[httpx.Request] = []

    def matches(self, request: httpx.Request) -> bool:
        if request.method != self.method:
            return False
        url_path = request.url.path
        if self.path.startswith("http"):
            return str(request.url).startswith(self.path)
        return url_path == self.path

    def respond(self) -> httpx.Response:
        if self.json_body is not None:
            return httpx.Response(
                self.status_code, json=self.json_body, headers=self.headers
            )
        if self.text is not None:
            return httpx.Response(
                self.status_code, text=self.text, headers=self.headers
            )
        if self.content is not None:
            return httpx.Response(
                self.status_code, content=self.content, headers=self.headers
            )
        return httpx.Response(self.status_code, headers=self.headers)


class MockServer:
    """順序非依存の MockRoute コレクション。最後に通った route を ``last_call`` で得る。"""

    def __init__(self, routes: list[MockRoute] | None = None) -> None:
        self.routes = routes or []
        self.unmatched: list[httpx.Request] = []
        self.history: list[tuple[MockRoute, httpx.Request]] = []

    def add(self, route: MockRoute) -> MockRoute:
        self.routes.append(route)
        return route

    def __call__(self, request: httpx.Request) -> httpx.Response:
        for r in self.routes:
            if r.matches(request):
                r.calls.append(request)
                self.history.append((r, request))
                return r.respond()
        self.unmatched.append(request)
        return httpx.Response(
            404, json={"error": "no route matched", "url": str(request.url)}
        )


def make_client(server: MockServer, **kwargs: Any) -> LcscClient:
    """``MockServer`` を ``httpx.MockTransport`` 経由で挿した ``LcscClient`` を返す。

    ``kwargs`` で ``min_interval`` / ``max_retries`` 等のクライアント設定を上書き可能。
    """
    transport = httpx.MockTransport(server)
    http = httpx.Client(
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
    defaults = {"min_interval": 0.0, "max_retries": 0}
    defaults.update(kwargs)
    return LcscClient(http_client=http, **defaults)


# ---------------------------------------------------------------------------
# 共通 pytest fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def server():
    """空の MockServer (テスト関数内で routes.add() する)。"""
    return MockServer()


@pytest.fixture
def mocked_client(server):
    """MockServer を挿した LcscClient (auto close)。"""
    c = make_client(server)
    try:
        yield c
    finally:
        c.close()


@pytest.fixture
def load():
    """JSON フィクスチャローダー。"""
    return _load
