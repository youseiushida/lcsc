"""データシート PDF ダウンローダ。

LCSC のデータシートは ``https://datasheet.lcsc.com/datasheet/pdf/{hash}.pdf`` の形式で、
hash は商品オブジェクトの ``pdf_url`` フィールドから抽出する。
"""
from __future__ import annotations

from pathlib import Path
from typing import BinaryIO, TYPE_CHECKING, Union

from ..errors import LcscError, LcscHTTPError
from ..models import Product

if TYPE_CHECKING:
    from ..client import LcscClient


# 8 KB チャンクで stream
_CHUNK = 8 * 1024


class DatasheetAPI:
    def __init__(self, client: "LcscClient") -> None:
        self._c = client

    def get_url(self, product: Product) -> str | None:
        """商品オブジェクトからデータシート URL を取り出す。

        ``pdf_url`` が無い場合は ``pdf_link_url`` (メーカー公式 URL) にフォールバック。
        どちらも無ければ None。
        """
        return product.pdf_url or product.pdf_link_url

    def download(
        self,
        product_or_url: Union[Product, str],
        dst: Union[str, Path, BinaryIO],
    ) -> Path | None:
        """PDF をダウンロード。

        :param product_or_url: ``Product`` または PDF URL 文字列
        :param dst: 保存先パス (``str``/``Path``) または書き込み可能ファイルオブジェクト
        :return: 保存したファイルの ``Path`` (ファイルオブジェクト渡しのときは ``None``)
        :raises LcscError: 商品から URL が取れない / レスポンスが PDF でない
        """
        if isinstance(product_or_url, Product):
            url = self.get_url(product_or_url)
            if not url:
                raise LcscError(
                    f"No datasheet URL for product {product_or_url.product_code}"
                )
        else:
            url = product_or_url

        resp = self._c.request_raw(
            "GET", url, absolute=True,
            headers={"accept": "application/pdf,*/*"},
        )
        body = resp.content
        if not body.startswith(b"%PDF"):
            raise LcscError(
                f"Datasheet URL did not return a PDF (Content-Type="
                f"{resp.headers.get('content-type')!r}, len={len(body)})"
            )

        if hasattr(dst, "write"):
            dst.write(body)  # type: ignore[union-attr]
            return None
        path = Path(dst)  # type: ignore[arg-type]
        path.write_bytes(body)
        return path
