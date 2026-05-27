# LCSC ライブラリ / CLI 設計メモ

`docs/LCSC_API.md` の調査結果を踏まえ、ライブラリと CLI を実装する際の方針メモ。

## 推奨スタック
- Python 3.13 + httpx (sync/async 両対応) + pydantic v2 (レスポンス schema)
- CLI: typer + rich (テーブル/プログレス表示)
- テスト: pytest + respx (httpx モック)
- ドキュメント自動生成: typer の `--help` をそのまま採用

## モジュール分割案

```
lcsc/
  __init__.py
  client.py         # 低レベル httpx ラッパー (User-Agent/共通ヘッダ/エラー変換)
  errors.py         # LcscError, LcscInvalidField, LcscProductNotFound, LcscWafBlocked
  models.py         # pydantic モデル (Product, Category, FilterGroup, PriceLadder, Spec, Brand...)
  api/
    suggest.py      # /search/v2/pre (v1 /search/pre は省略推奨)
    search.py       # /search/v3/global - シナリオ判定
    catalog.py      # /home/category, /product/category/tree, /product/category/all/parent/level
    product.py      # /product/query/list, /product/query/param/group,
                    #   /product/detail (JSON, productCode+productId 必須),
                    #   /product-detail/{code}.html (HTML フォールバック)
    brand.py        # /product/brand/detail/{brandId}
    third.py        # /search/third (keyword/productCode), /search/has/third/stock
    discount.py     # /discount/product/search/list, /discount/product/search/param/group
    home.py         # /home/popular/products, /home/index/recommend
    datasheet.py    # datasheet.lcsc.com のダウンローダ
  utils/
    sanitize.py     # ユーザー入力から WAF トリガ文字を除去
  cli.py            # typer エントリポイント
```

## 高レベル API (思想)

ユーザが「LCSC で部品検索するのめんどい」のを解消するための、3 つの抽象レイヤ:

### Layer 1: 生 API クライアント
HAR で見たエンドポイントをそのまま型付きで叩ける。

```python
from lcsc import LcscClient
c = LcscClient()
suggest = c.search.suggest("Displ")
scenario = c.search.dispatch("Displayport")
filters = c.product.filter_groups(catalog_ids=[960])
page = c.product.list_(catalog_ids=[960], page_size=25)
detail = c.product.detail("C475897")
c.datasheet.download("C475897", "./out.pdf")
```

### Layer 2: 検索ヘルパ (`.search(...)`)
ユーザ入力 1 個から最適な呼び出し列を組み立てる (5 シーン分岐):

```python
results = c.search("CYPD3120-40LQXI")
# 内部で:
#   1) /search/v3/global を叩いて scene を判定
#   2) REDIRECT_PRODUCT_DETAIL  → tipProductDetailUrlVO.productCode で product detail (1 件)
#   3) REDIRECT_BRAND_DETAIL    → brandUrlMap.brandId で brand/detail
#   4) FULL_MATCH + exactMatchResult があれば → そのまま 1 件返す (★1 API コール)
#   5) FULL_MATCH + topResults                → topResults[0].catalogId で product/query/list
#   6) PARTIAL_MATCH            → brandVOS から候補を提示してユーザに選ばせる
#   7) NO_RESULT                → 「該当なし」
```

**重要**: `exactMatchResult` を優先利用すると、`product/query/list` を呼ばずに **1 API コール** で詳細データが取れる。これは大幅な性能改善 (実測でも動作確認済)。

### Layer 3: スキーマ駆動フィルタ (`.filter(...)`)
カテゴリ内で動的属性をビルダー的に設定:

```python
q = c.category(949).filter()              # filter_groups を内部で取得
q.brand("Infineon/CYPRESS")                # 名前→brandId 解決
q.param("Operating Temperature", "-40℃~+85℃")
q.package("QFN-40-EP(6x6)")
q.in_stock().rohs()
for p in q.iter(page_size=100):
    print(p.product_code, p.product_model, p.price_at(qty=100))
```

## CLI コマンド案 (typer)

```
lcsc suggest "Displ"                     # サジェスト v2 (4タイプ)
lcsc search "CYPD3120-40LQXI"            # 1 件特定 or リスト or ブランド (シーン自動)
lcsc search "100k resistor" --catalog 30 # カテゴリ絞り込み
lcsc category list                       # トップ16カテゴリ
lcsc category list --master              # トップ40 (全マスター)
lcsc category tree --root 17             # サブツリー表示
lcsc category breadcrumb 949             # 親階層パンくず
lcsc category 949 filters                # フィルタ選択肢
lcsc category 949 search                 # インタラクティブな絞り込み (rich.prompt)
lcsc detail C475897                      # 商品詳細を表示 (HTML 経由)
lcsc detail C475897 --product-id 482344  # JSON API 経由 (高速)
lcsc detail C475897 --json               # JSON 出力
lcsc brand 199                           # ブランド詳細 (Infineon/CYPRESS)
lcsc brand 199 --catalogs                # そのブランドの取扱カテゴリ
lcsc datasheet C475897 [-o out.pdf]      # PDF ダウンロード
lcsc third-party "Displayport"           # サードパーティキーワード検索
lcsc third-party C475897 --by-code       # 単一商品の三方在庫
lcsc popular                              # 人気商品 18 件
lcsc deals --hot                          # ホット割引商品
```

## レート制限/再試行ポリシー
- デフォルト: 並行 1、最低 200 ms 間隔 (5 req/s)
- 429/5xx: 指数バックオフで 3 回再試行
- `httpx.AsyncClient` を使う場合は `httpx.Limits(max_keepalive_connections=2)` で控えめに

## エラー処理
レスポンスエンベロープの `code` を見て例外化:
```python
class LcscError(Exception): ...
class LcscInvalidField(LcscError): ...   # code 405
class LcscEmptyResult(LcscError): ...    # totalRow=0 を例外にするかはオプション
```

## キャッシュ戦略
- `home/category`: ローカルにキャッシュ (24h 程度)、`country/data/version` を見て無効化
- `product-detail/{code}.html`: 短いキャッシュ (15 分)、価格/在庫がリアルタイムなので長期キャッシュは禁
- `datasheet.lcsc.com/.../*.pdf`: ハッシュ URL なので完全キャッシュ可

## ライセンス & 規約
- `www.lcsc.com/robots.txt` 要確認 (ライブラリ README に明記)
- 営利目的の大量スクレイピングは規約違反になる可能性
- README に「不公式・無保証・教育/個人利用向け」を明記

## テスト計画
- respx で各 API のモック (HAR 由来の固定レスポンス)
- 統合テスト: 環境変数 `LCSC_LIVE_TEST=1` のとき実 API を 1 ラウンドだけ叩く
- スキーマ ドリフト検知: 月次で実 API を叩いて pydantic モデルと突き合わせ
