"""ホーム/補助系 API。"""
from __future__ import annotations

from typing import TYPE_CHECKING

from ..models import PopularProduct

if TYPE_CHECKING:
    from ..client import LcscClient


class HomeAPI:
    def __init__(self, client: "LcscClient") -> None:
        self._c = client

    def popular_products(self) -> list[PopularProduct]:
        """``/ftps/wm/home/popular/products`` — 18 件の人気商品。"""
        result = self._c.get_json("/ftps/wm/home/popular/products")
        return [PopularProduct.model_validate(p) for p in (result or [])]

    def recommend_state(self) -> dict:
        """``/ftps/wm/home/index/recommend`` — Deals/Hot/FlashSale の状態フラグ。"""
        return self._c.get_json("/ftps/wm/home/index/recommend") or {}

    def currencies(self) -> list[dict]:
        """``/wmsc/home/currency/get`` — サポート通貨 (USD/CNY/EUR/HKD)。"""
        return self._c.get_json("/wmsc/home/currency/get") or []

    def languages(self) -> list[dict]:
        """``/wmsc/home/language/config`` — サポート言語 (9 種)。"""
        return self._c.get_json("/wmsc/home/language/config") or []

    def country_data_version(self) -> str:
        """``/wmsc/country/data/version`` — 国家データのバージョン文字列。"""
        return self._c.get_json("/wmsc/country/data/version") or ""

    def country_data(self) -> dict:
        """``/wmsc/country/data/load`` — 全国家/省コードのマスター。"""
        return self._c.get_json("/wmsc/country/data/load") or {}
