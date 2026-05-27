"""キーワード → 商品 1 件特定 → データシートダウンロードまでの最小サンプル (改訂版)。

API ベース実装:
  - 商品詳細は /ftps/wm/product/detail (JSON) を使う (HTML パース不要)
  - 検索シナリオ判定で REDIRECT_PRODUCT_DETAIL のときは productCode のみで取得
  - FULL_MATCH の `exactMatchResult` を優先利用

`python docs/SAMPLES/flow_keyword_to_pdf.py` で実行。
"""
import json
import re
from pathlib import Path

import httpx

BASE = "https://wmsc.lcsc.com"
DETAIL_HTML = "https://www.lcsc.com/product-detail"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/148.0.0.0"


def make_client() -> httpx.Client:
    return httpx.Client(
        timeout=30,
        follow_redirects=True,
        headers={
            "accept": "application/json, text/plain, */*",
            "accept-language": "en",
            "content-type": "application/json;charset=UTF-8",
            "origin": "https://www.lcsc.com",
            "referer": "https://www.lcsc.com/",
            "user-agent": UA,
        },
    )


def suggest(client: httpx.Client, keyword: str) -> dict:
    """サジェスト v2 (Category/Manufacturer/Query/MPN)."""
    r = client.get(f"{BASE}/ftps/wm/search/v2/pre", params={"keyword": keyword})
    r.raise_for_status()
    return r.json()["result"]


def dispatch(client: httpx.Client, keyword: str) -> dict:
    """検索シナリオ判定 (search/v3/global)."""
    body = {
        "keyword": keyword, "secondKeyword": "",
        "brandIdList": [], "catalogIdList": [],
        "isStock": False, "isAsianBrand": False,
        "isDeals": False, "isEnvironment": False,
    }
    r = client.post(f"{BASE}/ftps/wm/search/v3/global", json=body)
    r.raise_for_status()
    return r.json()["result"]


def list_products(client: httpx.Client, *, catalog_ids: list[int], keyword: str = "",
                  global_keyword: str = "", scene: str = "",
                  brand_ids: list[str] | None = None,
                  encap_values: list[str] | None = None,
                  param_map: dict | None = None,
                  product_arrange_list: list[str] | None = None,
                  in_stock: bool = False, environment_only: bool = False,
                  asian_brand: bool = False, deals_only: bool = False,
                  other_suppliers: bool = False,
                  sort_field: str | None = None, sort_type: str = "desc",
                  page: int = 1, page_size: int = 25) -> dict:
    body = {
        "keyword": keyword,
        "globalKeyword": global_keyword,
        "scene": scene or ("FULL_MATCH" if global_keyword else ""),
        "catalogIdList": catalog_ids,
        "brandIdList": brand_ids or [],
        "encapValueList": encap_values or [],
        "paramNameValueMap": param_map or {},
        "productArrangeList": product_arrange_list or [],
        "isStock": in_stock, "isOtherSuppliers": other_suppliers,
        "isAsianBrand": asian_brand, "isDeals": deals_only,
        "isEnvironment": environment_only,
        "currentPage": page, "pageSize": min(page_size, 100),
    }
    if sort_field:
        body["sortField"] = sort_field
        body["sortType"] = sort_type
    r = client.post(f"{BASE}/ftps/wm/product/query/list", json=body)
    r.raise_for_status()
    return r.json()["result"]


def product_detail(client: httpx.Client, product_code: str,
                   product_id: int | None = None) -> dict:
    """商品詳細。productId が分かれば JSON API、なければ HTML 経由。"""
    if product_id is not None:
        r = client.get(
            f"{BASE}/ftps/wm/product/detail",
            params={"productCode": product_code, "productId": product_id},
        )
        r.raise_for_status()
        d = r.json()
        if d.get("code") != 200:
            raise RuntimeError(f'API error: {d.get("msg")}')
        return {"webData": d["result"], "overviewData": None}
    # HTML フォールバック
    r = client.get(
        f"{DETAIL_HTML}/{product_code}.html",
        headers={"accept": "text/html"},
    )
    r.raise_for_status()
    m = re.search(
        r'<script[^>]*id="__NEXT_DATA__"[^>]*>(.*?)</script>',
        r.text, re.DOTALL,
    )
    if not m:
        raise RuntimeError("No __NEXT_DATA__ found")
    data = json.loads(m.group(1))
    pp = data["props"]["pageProps"]
    if pp.get("dataIsNull"):
        raise RuntimeError(f"Product {product_code} does not exist")
    return {"webData": pp["webData"], "overviewData": pp.get("overviewData")}


def brand_detail(client: httpx.Client, brand_id: int | str) -> dict:
    r = client.get(f"{BASE}/ftps/wm/product/brand/detail/{brand_id}")
    r.raise_for_status()
    return r.json()["result"]


def download_pdf(client: httpx.Client, pdf_url: str, dst: Path) -> Path:
    r = client.get(pdf_url, headers={"accept": "application/pdf"})
    r.raise_for_status()
    if not r.content.startswith(b"%PDF"):
        raise RuntimeError("Not a PDF (got HTML/error)")
    dst.write_bytes(r.content)
    return dst


def search(client: httpx.Client, keyword: str) -> dict:
    """高レベル: キーワード 1 個から最適な詳細データを返す。"""
    sc = dispatch(client, keyword)
    scene = sc["scene"]

    if scene == "REDIRECT_PRODUCT_DETAIL":
        # LCSC コード完全一致 → productCode のみで取得
        pc = sc["tipProductDetailUrlVO"]["productCode"]
        return {"type": "detail", "scene": scene, **product_detail(client, pc)}

    if scene == "REDIRECT_BRAND_DETAIL":
        bid = sc["brandUrlMap"]["brandId"]
        return {"type": "brand", "scene": scene, "brand": brand_detail(client, bid)}

    if scene == "FULL_MATCH":
        # 1) exactMatchResult があれば即返す (1 件のフル商品オブジェクト)
        em = sc.get("exactMatchResult") or []
        if em:
            p = em[0]
            return {"type": "exact", "scene": scene,
                    "webData": p, "overviewData": None}
        # 2) なければ topResults[0].catalogId で product/query/list
        top = sc.get("topResults") or []
        if top:
            cid = top[0]["catalogId"]
            page = list_products(client, catalog_ids=[cid],
                                 global_keyword=keyword, page_size=25)
            return {"type": "list", "scene": scene,
                    "catalogId": cid, "page": page}

    if scene == "PARTIAL_MATCH":
        return {"type": "partial", "scene": scene,
                "brands": sc.get("brandVOS") or []}

    if scene == "NO_RESULT":
        return {"type": "empty", "scene": scene}

    # fallback: keyword フリー検索
    page = list_products(client, catalog_ids=[], keyword=keyword, page_size=10)
    return {"type": "fallback", "scene": scene, "page": page}


def main():
    keyword = "CYPD3120-40LQXI"
    with make_client() as c:
        # 1. オートコンプリート (任意)
        s = suggest(c, "CYPD")
        types = [t["type"] for t in s]
        print(f"[suggest] types: {types}")

        # 2. 高レベル検索 (シナリオ自動判定)
        result = search(c, keyword)
        print(f"[search] type={result['type']} scene={result['scene']}")

        web = result.get("webData")
        if not web and result["type"] == "list":
            web = result["page"]["dataList"][0]
        if not web:
            print(f"[search] no product, result: {result}")
            return

        print(f"[detail] {web['productCode']} | {web['productModel']} | "
              f"{web['brandNameEn']} | {web['encapStandard']}")
        print(f"        intro: {web.get('productIntroEn')}")
        if web.get("productPriceList"):
            p1 = web["productPriceList"][0]
            print(f"        first-qty price: {p1['currencySymbol']}{p1['usdPrice']}")
        print(f"        stock: {web.get('stockNumber')}")
        if web.get("paramVOList"):
            for spec in web["paramVOList"]:
                print(f"        spec: {spec['paramNameEn']} = {spec['paramValueEn']}")
        if result.get("overviewData") and result["overviewData"].get("productFeaturesEn"):
            feats = result["overviewData"]["productFeaturesEn"]
            print(f"        features: {feats[:200]}...")

        # 3. データシート
        pdf_url = web.get("pdfUrl")
        if pdf_url:
            out = Path(__file__).parent / f"{web['productCode']}.pdf"
            download_pdf(c, pdf_url, out)
            print(f"[pdf] downloaded -> {out} ({out.stat().st_size} bytes)")
        else:
            print("[pdf] no datasheet")


if __name__ == "__main__":
    main()
