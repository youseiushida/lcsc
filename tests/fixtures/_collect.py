"""フィクスチャ収集スクリプト。

実 API を叩いて JSON レスポンスを ``tests/fixtures/`` に保存する。
ユニットテストはこの JSON ファイルを ``respx`` のモック応答として使う。

実行: ``python tests/fixtures/_collect.py``

このスクリプトはネットワーク必須なので、CI では実行せず、開発者がローカルで 1 回回すか、
API スキーマが変わった時だけ再生する。
"""
from __future__ import annotations

import json
from pathlib import Path

import httpx

BASE = "https://wmsc.lcsc.com"
HDRS = {
    "accept": "application/json, text/plain, */*",
    "accept-language": "en",
    "content-type": "application/json;charset=UTF-8",
    "origin": "https://www.lcsc.com",
    "referer": "https://www.lcsc.com/",
    "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/148.0",
}

OUT_DIR = Path(__file__).parent


def save(name: str, data) -> None:
    path = OUT_DIR / name
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"  saved {name} ({path.stat().st_size // 1024} KB)")


def main() -> None:
    print("Collecting fixtures...")
    with httpx.Client(headers=HDRS, timeout=60, follow_redirects=True) as c:

        # ===== Suggest v2 =====
        print("\n[suggest v2]")
        for q, fname in [
            ("Displ", "suggest_v2_displ.json"),
            ("CYPD3120", "suggest_v2_mpn.json"),
            ("STM32", "suggest_v2_query.json"),
            ("YAGEO", "suggest_v2_manufacturer.json"),
            ("xyzzy_nope_zzz", "suggest_v2_empty.json"),
        ]:
            r = c.get(f"{BASE}/ftps/wm/search/v2/pre", params={"keyword": q})
            save(fname, r.json())

        # ===== Suggest v1 =====
        r = c.get(f"{BASE}/ftps/wm/search/pre", params={"keyword": "STM32"})
        save("suggest_v1_stm32.json", r.json())

        # ===== Search v3/global (各 scene) =====
        print("\n[search v3/global - all scenes]")
        for keyword, fname in [
            ("CYPD3120-40LQXI", "search_v3_full_match.json"),
            ("Displayport", "search_v3_full_match_topresults.json"),
            ("C475897", "search_v3_redirect_product.json"),
            ("YAGEO", "search_v3_redirect_brand.json"),
            ("xyzzy_nope_zzz", "search_v3_no_result.json"),
            ("\n\t\rmcu", "search_v3_partial_match.json"),
        ]:
            body = {
                "keyword": keyword, "secondKeyword": "",
                "brandIdList": [], "catalogIdList": [],
                "isStock": False, "isAsianBrand": False,
                "isDeals": False, "isEnvironment": False,
            }
            r = c.post(f"{BASE}/ftps/wm/search/v3/global", json=body)
            save(fname, r.json())

        # ===== Category trees =====
        print("\n[catalog trees]")
        # home/category は重い (~330KB) ので、トップだけ保存する版を別途作る
        r = c.get(f"{BASE}/ftps/wm/home/category")
        full = r.json()
        save("home_category_full.json", full)
        # トップだけ (children を空にしたミニ版) も用意
        if full.get("result"):
            mini = {
                "code": full["code"],
                "msg": full["msg"],
                "result": [
                    {**n, "childCategoryList": []} for n in full["result"]
                ],
                "ok": full["ok"],
            }
            save("home_category_mini.json", mini)

        r = c.get(f"{BASE}/ftps/wm/product/category/tree")
        full2 = r.json()
        # tree も重いので mini を作る
        if full2.get("result"):
            mini2 = {
                "code": full2["code"], "msg": full2["msg"], "ok": full2["ok"],
                "result": [
                    {**n, "childrenList": []} for n in full2["result"]
                ],
            }
            save("category_tree_mini.json", mini2)

        r = c.get(
            f"{BASE}/ftps/wm/product/category/all/parent/level",
            params={"catalogId": 949},
        )
        save("category_breadcrumb.json", r.json())

        # ===== Product param/group =====
        print("\n[product/query/param/group]")
        body = {
            "catalogIdList": [949], "paramNameValueMap": {},
            "brandIdList": [], "encapValueList": [],
        }
        r = c.post(f"{BASE}/ftps/wm/product/query/param/group", json=body)
        save("param_group_cat949.json", r.json())

        # シンプルなカテゴリ (1199 = Chip Resistor, パッケージ/メーカー多数)
        body = {
            "catalogIdList": [1199], "paramNameValueMap": {},
            "brandIdList": [], "encapValueList": [],
        }
        r = c.post(f"{BASE}/ftps/wm/product/query/param/group", json=body)
        save("param_group_cat1199.json", r.json())

        # ===== Product list =====
        print("\n[product/query/list]")
        body = {
            "keyword": "", "globalKeyword": "CYPD3120", "scene": "FULL_MATCH",
            "catalogIdList": [949], "brandIdList": [], "encapValueList": [],
            "isStock": False, "isOtherSuppliers": False,
            "isAsianBrand": False, "isDeals": False, "isEnvironment": False,
            "paramNameValueMap": {}, "productArrangeList": [],
            "currentPage": 1, "pageSize": 5,
        }
        r = c.post(f"{BASE}/ftps/wm/product/query/list", json=body)
        save("product_list_cypd3120.json", r.json())

        # 単一カテゴリ全件 (大量結果)
        body2 = dict(body)
        body2.update(
            {"globalKeyword": "", "scene": "", "catalogIdList": [1199], "pageSize": 3}
        )
        r = c.post(f"{BASE}/ftps/wm/product/query/list", json=body2)
        save("product_list_resistor.json", r.json())

        # ===== Product detail (JSON) =====
        print("\n[product/detail JSON]")
        r = c.get(
            f"{BASE}/ftps/wm/product/detail",
            params={"productCode": "C475897", "productId": "482344"},
        )
        save("product_detail_c475897.json", r.json())

        # 存在しない productCode
        r = c.get(
            f"{BASE}/ftps/wm/product/detail",
            params={"productCode": "C99999999", "productId": "99999999"},
        )
        save("product_detail_not_found.json", r.json())

        # ===== Brand detail =====
        print("\n[brand/detail]")
        for bid, fname in [
            (199, "brand_detail_infineon.json"),
            (396, "brand_detail_yageo.json"),
            (100, "brand_detail_ti.json"),
        ]:
            r = c.get(f"{BASE}/ftps/wm/product/brand/detail/{bid}")
            save(fname, r.json())

        # ===== Third-party =====
        print("\n[search/third]")
        body = {"currentPage": 1, "pageSize": 3, "keyword": "Displayport"}
        r = c.post(f"{BASE}/ftps/wm/search/third", json=body)
        save("third_search_displayport.json", r.json())

        body = {"currentPage": 1, "pageSize": 3, "productCode": "C475897",
                "from": "detail"}
        r = c.post(f"{BASE}/ftps/wm/search/third", json=body)
        save("third_for_product_c475897.json", r.json())

        r = c.get(
            f"{BASE}/ftps/wm/search/has/third/stock",
            params={"productCode": "C475897"},
        )
        save("third_has_stock_c475897.json", r.json())

        # ===== Discount =====
        print("\n[discount]")
        body = {"currentPage": 1, "pageSize": 3, "isHot": 1}
        r = c.post(f"{BASE}/ftps/wm/discount/product/search/list", json=body)
        save("discount_hot_list.json", r.json())

        r = c.post(f"{BASE}/ftps/wm/discount/product/search/param/group", json={})
        save("discount_param_group.json", r.json())

        # ===== Home / auxiliary =====
        print("\n[home/aux]")
        r = c.get(f"{BASE}/ftps/wm/home/popular/products")
        save("home_popular.json", r.json())

        r = c.get(f"{BASE}/ftps/wm/home/index/recommend")
        save("home_recommend.json", r.json())

        r = c.get(f"{BASE}/wmsc/home/currency/get")
        save("currency_get.json", r.json())

        r = c.get(f"{BASE}/wmsc/home/language/config")
        save("language_config.json", r.json())

        r = c.get(f"{BASE}/wmsc/country/data/version")
        save("country_version.json", r.json())

        # ===== Error responses =====
        print("\n[error responses]")
        # 405 Invalid field (empty body)
        r = c.post(f"{BASE}/ftps/wm/product/query/list", json={})
        save("error_405_invalid_field.json", r.json())

        # 500 Invalid request param (type error)
        r = c.post(
            f"{BASE}/ftps/wm/product/query/list",
            json={"catalogIdList": "949", "currentPage": 1, "pageSize": 1,
                  "isStock": False, "isOtherSuppliers": False,
                  "isAsianBrand": False, "isDeals": False, "isEnvironment": False,
                  "keyword": "", "brandIdList": [], "encapValueList": [],
                  "paramNameValueMap": {}, "productArrangeList": []},
        )
        save("error_500_invalid_param.json", r.json())

        # 405 product not exist
        r = c.get(
            f"{BASE}/ftps/wm/product/detail",
            params={"productCode": "NONEXISTENT", "productId": "999"},
        )
        save("error_405_product_not_exist.json", r.json())

    print("\nDone.")


if __name__ == "__main__":
    main()
