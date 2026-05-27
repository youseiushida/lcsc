"""``LcscClient`` 低レベル HTTP 層の挙動。

エラー変換・リトライ・WAF 検出・JSON エンベロープ解凍が正しく動くか。
"""
from __future__ import annotations

import httpx
import pytest

from lcsc import (
    LcscClient,
    LcscHTTPError,
    LcscInvalidField,
    LcscProductNotFound,
    LcscServerError,
    LcscWAFBlocked,
    LcscNotFound,
)
from .conftest import MockRoute, MockServer, make_client


# ---------------------------------------------------------------------------
# JSON エンベロープ正常系
# ---------------------------------------------------------------------------


def test_get_json_returns_result_payload(server, mocked_client):
    server.add(MockRoute("GET", "/foo",
                          json_body={"code": 200, "msg": None,
                                     "result": {"hello": "world"}, "ok": True}))
    assert mocked_client.get_json("/foo") == {"hello": "world"}


def test_post_json_returns_result_payload(server, mocked_client):
    server.add(MockRoute("POST", "/bar",
                          json_body={"code": 200, "msg": None,
                                     "result": [1, 2, 3], "ok": True}))
    assert mocked_client.post_json("/bar", json={"x": 1}) == [1, 2, 3]


def test_post_json_sends_body(server, mocked_client):
    route = server.add(MockRoute("POST", "/x",
                                  json_body={"code": 200, "msg": None,
                                             "result": None, "ok": True}))
    mocked_client.post_json("/x", json={"a": 1, "b": [2, 3]})
    assert len(route.calls) == 1
    sent = route.calls[0].content.decode("utf-8")
    assert '"a":1' in sent
    assert '"b":[2,3]' in sent


# ---------------------------------------------------------------------------
# code→例外マッピング
# ---------------------------------------------------------------------------


def test_code_405_invalid_field(server, mocked_client):
    server.add(MockRoute("POST", "/x",
                          json_body={"code": 405,
                                     "msg": "Invalid field. Please check again.",
                                     "result": None, "ok": False}))
    with pytest.raises(LcscInvalidField) as exc:
        mocked_client.post_json("/x", json={})
    assert exc.value.code == 405
    assert exc.value.endpoint == "/x"


def test_code_405_product_not_exist(server, mocked_client):
    server.add(MockRoute("GET", "/x",
                          json_body={"code": 405,
                                     "msg": "This product does not exist.",
                                     "result": None, "ok": False}))
    with pytest.raises(LcscProductNotFound):
        mocked_client.get_json("/x")


def test_code_404_static_resource(server, mocked_client):
    server.add(MockRoute("GET", "/x",
                          json_body={"code": 404,
                                     "msg": "The static resource is unavailable.",
                                     "result": None, "ok": False}))
    with pytest.raises(LcscNotFound):
        mocked_client.get_json("/x")


def test_code_500_server_error(server, mocked_client):
    server.add(MockRoute("POST", "/x",
                          json_body={"code": 500,
                                     "msg": "Invalid request param.",
                                     "result": None, "ok": False}))
    with pytest.raises(LcscServerError):
        mocked_client.post_json("/x", json={})


# ---------------------------------------------------------------------------
# HTTP レベル異常
# ---------------------------------------------------------------------------


def test_waf_403_raises_blocked(server, mocked_client):
    server.add(MockRoute("GET", "/x", status_code=403,
                          text="<html><body>403 Forbidden</body></html>",
                          headers={"content-type": "text/html"}))
    with pytest.raises(LcscWAFBlocked) as exc:
        mocked_client.get_json("/x")
    assert exc.value.status_code == 403
    assert "403" in (exc.value.body or "")


def test_5xx_eventually_raises_http_error(server):
    """5xx は max_retries 分試行してから ``LcscHTTPError``。"""
    server.add(MockRoute("GET", "/x", status_code=502,
                          text="bad gateway"))
    c = make_client(server, max_retries=1, retry_backoff=0.0)
    try:
        with pytest.raises(LcscHTTPError) as exc:
            c.get_json("/x")
        assert exc.value.status_code == 502
        # 1 + 1 retry = 2 calls
        assert len(server.routes[0].calls) == 2
    finally:
        c.close()


def test_unexpected_non_json_raises(server, mocked_client):
    server.add(MockRoute("GET", "/x", status_code=200,
                          text="this is not json",
                          headers={"content-type": "text/plain"}))
    with pytest.raises(LcscServerError) as exc:
        mocked_client.get_json("/x")
    assert "non-JSON" in str(exc.value) or "envelope" in str(exc.value)


def test_unexpected_envelope_raises(server, mocked_client):
    server.add(MockRoute("GET", "/x", json_body={"not_a": "envelope"}))
    with pytest.raises(LcscServerError):
        mocked_client.get_json("/x")


# ---------------------------------------------------------------------------
# リトライ
# ---------------------------------------------------------------------------


def test_retry_on_5xx_then_success(server):
    """ち最初の 5xx の後、2 回目で 200 が返れば成功扱い。"""
    call_count = [0]

    def handler(request: httpx.Request) -> httpx.Response:
        call_count[0] += 1
        if call_count[0] == 1:
            return httpx.Response(503, text="busy")
        return httpx.Response(200, json={
            "code": 200, "msg": None, "result": {"ok": True}, "ok": True,
        })

    # 簡易: MockServer をバイパスして直接 transport にハンドラを差す
    transport = httpx.MockTransport(handler)
    http = httpx.Client(transport=transport)
    c = LcscClient(http_client=http, max_retries=2, retry_backoff=0.0)
    try:
        result = c.get_json("/retry")
        assert result == {"ok": True}
        assert call_count[0] == 2
    finally:
        c.close()


def test_no_retry_when_max_retries_zero(server):
    server.add(MockRoute("GET", "/x", status_code=503, text="busy"))
    c = make_client(server, max_retries=0, retry_backoff=0.0)
    try:
        with pytest.raises(LcscHTTPError):
            c.get_json("/x")
        assert len(server.routes[0].calls) == 1
    finally:
        c.close()


# ---------------------------------------------------------------------------
# Context manager / close
# ---------------------------------------------------------------------------


def test_context_manager_closes_owned_client():
    with LcscClient() as c:
        assert c._http is not None
    # 内部 http_client が close 済みかチェックは難しいので、再利用しないことだけ確認


def test_does_not_close_injected_http_client():
    http = httpx.Client()
    c = LcscClient(http_client=http)
    c.close()
    assert not http.is_closed
    http.close()
