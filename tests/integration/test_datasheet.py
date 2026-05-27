"""``DatasheetAPI`` のインテグレーション (PDF ダウンロード)。"""
from __future__ import annotations

import io
from pathlib import Path

import pytest

from lcsc import LcscError
from lcsc.models import Product

from .conftest import MockRoute


# minimal PDF byte sequence
_FAKE_PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\nxref\n%%EOF\n"


def _make_product(pdf_url: str | None = "https://datasheet.lcsc.com/datasheet/pdf/abc.pdf",
                  pdf_link_url: str | None = None) -> Product:
    return Product.model_validate({
        "productId": 1, "productCode": "C1", "productModel": "X",
        "brandId": 1, "brandNameEn": "B", "catalogId": 1,
        "pdfUrl": pdf_url, "pdfLinkUrl": pdf_link_url,
    })


def test_get_url_returns_pdf_url():
    p = _make_product()
    assert "abc.pdf" in (p.pdf_url or "")


def test_get_url_falls_back_to_link():
    p = _make_product(pdf_url=None,
                       pdf_link_url="https://manufacturer.example/x.pdf")
    # API class method
    from lcsc.api.datasheet import DatasheetAPI
    from lcsc import LcscClient
    c = LcscClient()
    try:
        assert DatasheetAPI(c).get_url(p) == "https://manufacturer.example/x.pdf"
    finally:
        c.close()


def test_download_writes_file(server, mocked_client, tmp_path):
    server.add(MockRoute(
        "GET", "https://datasheet.lcsc.com/datasheet/pdf/abc.pdf",
        content=_FAKE_PDF,
        headers={"content-type": "application/pdf"},
    ))
    p = _make_product()
    dst = tmp_path / "out.pdf"
    path = mocked_client.datasheet.download(p, dst)
    assert path == dst
    assert dst.exists()
    assert dst.read_bytes().startswith(b"%PDF")


def test_download_accepts_url_string(server, mocked_client, tmp_path):
    server.add(MockRoute(
        "GET", "https://datasheet.lcsc.com/datasheet/pdf/abc.pdf",
        content=_FAKE_PDF,
        headers={"content-type": "application/pdf"},
    ))
    dst = tmp_path / "out.pdf"
    mocked_client.datasheet.download(
        "https://datasheet.lcsc.com/datasheet/pdf/abc.pdf", dst
    )
    assert dst.exists()


def test_download_accepts_file_object(server, mocked_client):
    server.add(MockRoute(
        "GET", "https://datasheet.lcsc.com/datasheet/pdf/abc.pdf",
        content=_FAKE_PDF,
        headers={"content-type": "application/pdf"},
    ))
    buf = io.BytesIO()
    result = mocked_client.datasheet.download(_make_product(), buf)
    assert result is None
    assert buf.getvalue().startswith(b"%PDF")


def test_download_rejects_non_pdf(server, mocked_client, tmp_path):
    server.add(MockRoute(
        "GET", "https://datasheet.lcsc.com/datasheet/pdf/abc.pdf",
        text="<html>not a pdf</html>",
        headers={"content-type": "text/html"},
    ))
    with pytest.raises(LcscError, match="did not return a PDF"):
        mocked_client.datasheet.download(_make_product(), tmp_path / "x.pdf")


def test_download_rejects_product_without_url(mocked_client, tmp_path):
    p = _make_product(pdf_url=None, pdf_link_url=None)
    with pytest.raises(LcscError, match="No datasheet URL"):
        mocked_client.datasheet.download(p, tmp_path / "x.pdf")
