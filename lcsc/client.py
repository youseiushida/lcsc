"""低レベル httpx クライアントと、各 API モジュールへのファサード。

``LcscClient`` は context manager (``with LcscClient() as c:``) として使うか、
``c.close()`` を明示的に呼ぶ。

API モジュールへは属性アクセス:
    c.suggest, c.search_api, c.catalog, c.product, c.brand,
    c.third, c.discount, c.home, c.datasheet

最上位ユーティリティ:
    c.search(keyword)  # 高レベル: シーン自動分岐
"""
from __future__ import annotations

import time
from typing import Any, Optional, TYPE_CHECKING

import httpx

from .errors import (
    LcscHTTPError,
    LcscServerError,
    LcscWAFBlocked,
    raise_from_response,
)

if TYPE_CHECKING:
    from .api.suggest import SuggestAPI
    from .api.search import SearchAPI
    from .api.catalog import CatalogAPI
    from .api.product import ProductAPI
    from .api.brand import BrandAPI
    from .api.third import ThirdPartyAPI
    from .api.discount import DiscountAPI
    from .api.home import HomeAPI
    from .api.datasheet import DatasheetAPI
    from .models import SearchResult


DEFAULT_BASE_URL = "https://wmsc.lcsc.com"
DEFAULT_DETAIL_HTML_URL = "https://www.lcsc.com/product-detail"
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/148.0.0.0 Safari/537.36"
)


class LcscClient:
    """LCSC 非公式 API の高レベル sync クライアント。

    :param base_url: API ホスト (テスト時の差し替え用)。default ``https://wmsc.lcsc.com``
    :param detail_html_url: 商品詳細 HTML のベース URL
    :param user_agent: ``User-Agent`` ヘッダ。**API 側で空 UA は 403**
    :param timeout: 1 リクエストのタイムアウト秒
    :param max_retries: 5xx / ConnectError 時のリトライ回数
    :param retry_backoff: リトライ間の指数バックオフ基底秒
    :param min_interval: 連続リクエスト間の最小間隔秒 (rate limit)
    :param http_client: 既存の ``httpx.Client`` を注入したい場合
    """

    def __init__(
        self,
        *,
        base_url: str = DEFAULT_BASE_URL,
        detail_html_url: str = DEFAULT_DETAIL_HTML_URL,
        user_agent: str = DEFAULT_USER_AGENT,
        timeout: float = 30.0,
        max_retries: int = 2,
        retry_backoff: float = 0.5,
        min_interval: float = 0.0,
        http_client: Optional[httpx.Client] = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.detail_html_url = detail_html_url.rstrip("/")
        self.user_agent = user_agent
        self.timeout = timeout
        self.max_retries = max_retries
        self.retry_backoff = retry_backoff
        self.min_interval = min_interval
        self._owns_http = http_client is None
        self._http = http_client or httpx.Client(
            timeout=timeout,
            follow_redirects=True,
            headers={
                "accept": "application/json, text/plain, */*",
                "accept-language": "en",
                "content-type": "application/json;charset=UTF-8",
                "origin": "https://www.lcsc.com",
                "referer": "https://www.lcsc.com/",
                "user-agent": user_agent,
            },
        )
        self._last_request_ts = 0.0

    # --- context manager / closing ---------------------------------------------------

    def __enter__(self) -> "LcscClient":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    def close(self) -> None:
        """所有している httpx.Client を閉じる。"""
        if self._owns_http:
            self._http.close()

    # --- 低レベル http ----------------------------------------------------------------

    def _wait_if_needed(self) -> None:
        if self.min_interval <= 0:
            return
        elapsed = time.monotonic() - self._last_request_ts
        if elapsed < self.min_interval:
            time.sleep(self.min_interval - elapsed)

    def _record_ts(self) -> None:
        self._last_request_ts = time.monotonic()

    def request_raw(
        self,
        method: str,
        path: str,
        *,
        params: Optional[dict[str, Any]] = None,
        json: Optional[Any] = None,
        headers: Optional[dict[str, str]] = None,
        absolute: bool = False,
    ) -> httpx.Response:
        """生 ``httpx.Response`` を返す低レベル呼び出し。

        - 自動でリトライ (5xx / ConnectError / TimeoutException)
        - WAF 403 を ``LcscWAFBlocked`` に変換
        - その他 HTTP 4xx/5xx を ``LcscHTTPError`` に変換
        """
        url = path if absolute else f"{self.base_url}{path}"
        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            self._wait_if_needed()
            try:
                resp = self._http.request(
                    method,
                    url,
                    params=params,
                    json=json,
                    headers=headers,
                )
            except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout) as e:
                last_exc = e
                if attempt < self.max_retries:
                    time.sleep(self.retry_backoff * (2**attempt))
                    continue
                raise LcscHTTPError(f"transport error after {attempt+1} attempts: {e}") from e
            finally:
                self._record_ts()
            # WAF 検出
            if resp.status_code == 403:
                # WAF は HTML を返す
                raise LcscWAFBlocked(
                    f"WAF blocked: {method} {url}",
                    status_code=403,
                    body=resp.text[:500],
                )
            if 500 <= resp.status_code < 600:
                # サーバエラーはリトライ
                if attempt < self.max_retries:
                    time.sleep(self.retry_backoff * (2**attempt))
                    continue
                raise LcscHTTPError(
                    f"server error {resp.status_code} for {method} {url}",
                    status_code=resp.status_code,
                    body=resp.text[:500],
                )
            if not resp.is_success:
                raise LcscHTTPError(
                    f"http {resp.status_code} for {method} {url}",
                    status_code=resp.status_code,
                    body=resp.text[:500],
                )
            return resp
        # ループ終端で raise されてないケース (理論上ありえない)
        raise LcscHTTPError(f"unreachable: {last_exc}")  # pragma: no cover

    def request_json(
        self,
        method: str,
        path: str,
        *,
        params: Optional[dict[str, Any]] = None,
        json: Optional[Any] = None,
    ) -> Any:
        """LCSC API エンベロープ ``{code, msg, result, ok}`` を解いて ``result`` を返す。

        ``code != 200`` は ``raise_from_response`` で適切な ``LcscAPIError`` 派生に変換。
        """
        resp = self.request_raw(method, path, params=params, json=json)
        try:
            data = resp.json()
        except ValueError as e:
            raise LcscServerError(0, f"non-JSON response: {resp.text[:200]}",
                                  endpoint=path) from e
        if not isinstance(data, dict) or "code" not in data:
            raise LcscServerError(0, f"unexpected envelope: {data!r}", endpoint=path)
        raise_from_response(data["code"], data.get("msg"), endpoint=path)
        return data.get("result")

    def get_json(self, path: str, *, params: Optional[dict[str, Any]] = None) -> Any:
        return self.request_json("GET", path, params=params)

    def post_json(self, path: str, *, json: Optional[Any] = None) -> Any:
        return self.request_json("POST", path, json=json)

    # --- API モジュール (lazy 属性) ----------------------------------------------------

    @property
    def suggest(self) -> "SuggestAPI":
        from .api.suggest import SuggestAPI
        if not hasattr(self, "_suggest"):
            self._suggest = SuggestAPI(self)
        return self._suggest

    @property
    def search_api(self) -> "SearchAPI":
        from .api.search import SearchAPI
        if not hasattr(self, "_search_api"):
            self._search_api = SearchAPI(self)
        return self._search_api

    @property
    def catalog(self) -> "CatalogAPI":
        from .api.catalog import CatalogAPI
        if not hasattr(self, "_catalog"):
            self._catalog = CatalogAPI(self)
        return self._catalog

    @property
    def product(self) -> "ProductAPI":
        from .api.product import ProductAPI
        if not hasattr(self, "_product"):
            self._product = ProductAPI(self)
        return self._product

    @property
    def brand(self) -> "BrandAPI":
        from .api.brand import BrandAPI
        if not hasattr(self, "_brand"):
            self._brand = BrandAPI(self)
        return self._brand

    @property
    def third(self) -> "ThirdPartyAPI":
        from .api.third import ThirdPartyAPI
        if not hasattr(self, "_third"):
            self._third = ThirdPartyAPI(self)
        return self._third

    @property
    def discount(self) -> "DiscountAPI":
        from .api.discount import DiscountAPI
        if not hasattr(self, "_discount"):
            self._discount = DiscountAPI(self)
        return self._discount

    @property
    def home(self) -> "HomeAPI":
        from .api.home import HomeAPI
        if not hasattr(self, "_home"):
            self._home = HomeAPI(self)
        return self._home

    @property
    def datasheet(self) -> "DatasheetAPI":
        from .api.datasheet import DatasheetAPI
        if not hasattr(self, "_datasheet"):
            self._datasheet = DatasheetAPI(self)
        return self._datasheet

    # --- 高レベル ---------------------------------------------------------------------

    def search(
        self,
        keyword: str,
        *,
        list_page_size: int = 25,
        fetch_full_detail: bool = True,
    ) -> "SearchResult":
        """高レベル検索。シーンを自動判定し、適切な結果型を返す。

        フロー (Section 4 参照):

        1. ``/ftps/wm/search/v3/global`` でシーン判定
        2. ``REDIRECT_PRODUCT_DETAIL`` → productCode で商品詳細 1 件
        3. ``REDIRECT_BRAND_DETAIL`` → brandId でブランド詳細
        4. ``FULL_MATCH`` + ``exactMatchResult`` → そのまま 1 件 (1 API コール)
        5. ``FULL_MATCH`` + ``topResults`` → 1 つ目の catalogId で list を取得
        6. ``PARTIAL_MATCH`` → brand 候補のみ
        7. ``NO_RESULT`` → empty

        :param fetch_full_detail: True なら REDIRECT_PRODUCT_DETAIL のときに別途
            ``product/detail`` API を叩いて 62 フィールド全部取得する (False なら
            tipProductDetailUrlVO の 4 フィールドのみ)
        """
        from .api.search import SearchAPI  # 循環回避
        return SearchAPI(self).search(
            keyword,
            list_page_size=list_page_size,
            fetch_full_detail=fetch_full_detail,
        )
