"""``/ftps/wm/product/brand/detail/{brandId}`` — ブランド (メーカー) 情報 API。"""
from __future__ import annotations

from typing import TYPE_CHECKING

from ..models import BrandDetail

if TYPE_CHECKING:
    from ..client import LcscClient


class BrandAPI:
    def __init__(self, client: "LcscClient") -> None:
        self._c = client

    def detail(self, brand_id: int) -> BrandDetail:
        """ブランド詳細 (ロゴ・会社概要・取扱カテゴリ)。"""
        result = self._c.get_json(f"/ftps/wm/product/brand/detail/{brand_id}")
        return BrandDetail.model_validate(result)
