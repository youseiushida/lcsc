# LCSC 非公式 API リファレンス（調査結果）

最終調査日: 2026-05-27
調査元: HARファイル 3本 (合計約 32 MB / 936 リクエスト) + 実 API ライブコール + フロント Nuxt チャンクから抽出した 173 エンドポイント定義

LCSC は公開 SDK を提供していないが、`www.lcsc.com` のフロントエンドが呼ぶ JSON API は (1) 完全にクッキー不要、(2) 認証不要、(3) CORS 上は `origin=https://www.lcsc.com` 期待だが実際にはチェックされない、という性質を持つ。User-Agent のみ事実上必須。

---

## 0. ホスト/全体像

| ドメイン | 用途 |
| --- | --- |
| `www.lcsc.com` | フロントエンド (Nuxt: 検索・カテゴリ、Next.js: 商品詳細) |
| `wmsc.lcsc.com` | メインの JSON API ホスト (`/ftps/wm/...`, `/wmsc/...`, `/mcrm/...`) |
| `datasheet.lcsc.com` | PDF データシート CDN |
| `assets.lcsc.com` | 商品画像 CDN |
| `static.lcsc.com` | 静的アセット (PDF.js ビューワ等) |
| `passport.lcsc.com` | SSO ログイン (検索だけなら不要) |
| `sentry.lcsc.com`, `monitor.lcsc.com` | テレメトリ (無視可) |

### エンドポイント全覧 (検索ライブラリ実装に必要なもの)

| メソッド | パス | 用途 |
| --- | --- | --- |
| `GET`  | `/ftps/wm/home/category` | ホーム表示用カテゴリツリー (16 トップ階層) |
| `GET`  | `/ftps/wm/product/category/tree` | 全 40 トップカテゴリ (`enCategoryCode` 含むマスター) |
| `GET`  | `/ftps/wm/product/category/all/parent/level?catalogId=...` | 指定カテゴリの親階層パンくず |
| `GET`  | `/ftps/wm/search/v2/pre?keyword=...` | サジェスト v2 (4 タイプ: Category/Manufacturer/Query/MPN) |
| `GET`  | `/ftps/wm/search/pre?keyword=...` | サジェスト v1 (古い、レスポンス形式違い) |
| `POST` | `/ftps/wm/search/v3/global` | キーワード→シナリオ判定 (5 scene) |
| `POST` | `/ftps/wm/product/query/param/group` | カテゴリ内のフィルタ選択肢取得 |
| `POST` | `/ftps/wm/product/query/list` | 商品リスト取得 (メイン検索結果) |
| `GET`  | `/ftps/wm/product/detail?productCode=...&productId=...` | **★ 商品詳細 (JSON 直接、HTML パース不要)** |
| `GET`  | `/ftps/wm/product/brand/detail/{brandId}` | ブランド (メーカー) 詳細 |
| `POST` | `/ftps/wm/search/third` | サードパーティ流通在庫検索 |
| `GET`  | `/ftps/wm/search/has/third/stock?productCode=...` | 単一商品の三方在庫有無 |
| `POST` | `/ftps/wm/discount/product/search/list` | ホーム用の「ホット/割引」商品 |
| `POST` | `/ftps/wm/discount/product/search/param/group` | 割引商品のフィルタ群 |
| `GET`  | `/ftps/wm/home/popular/products` | 人気商品 18 件 |
| `GET`  | `/ftps/wm/home/index/recommend` | ホームの Deals/Hot/FlashSale 状態 |
| `GET`  | `/wmsc/home/currency/get` | サポート通貨一覧 (USD/CNY/EUR/HKD) |
| `GET`  | `/wmsc/home/language/config` | サポート言語一覧 (9 言語) |
| `GET`  | `/wmsc/country/data/load` | 全国家/省コード (郵便用) |
| `GET`  | `https://www.lcsc.com/product-detail/{C-code}.html` | 商品詳細 (HTML、内部に `__NEXT_DATA__` JSON) — `product/detail` API と等価 |
| `GET`  | `https://datasheet.lcsc.com/datasheet/pdf/{hash}.pdf?productCode={C-code}` | PDF データシート直接 |

フロント Nuxt チャンクには **173 エンドポイント** が定義されており、上記以外は注文・ユーザー認証関連 (`/wmsc/authn/...`)、カート (`/wmsc/cart/...`)、見積り (`/wmsc/quote/...`)、配送計画 (`/wmsc/shipping/...`) など。検索ライブラリには不要なので本書ではスキップする。

---

## 1. リクエスト共通仕様

### 必須/推奨ヘッダ
```
User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/148.0
Content-Type: application/json;charset=UTF-8   # POST のとき
```
- **User-Agent は必須** (無いと 403 を返す。`curl/8` 等の素朴な UA でも OK)
- `Origin: https://www.lcsc.com` と `Referer: https://www.lcsc.com/` は付けても害は無いが必須ではない (チェックされていない)
- **Cookie 不要**: HAR 3本中、Cookie 送信は一度も無し

### レスポンスエンベロープ
全 JSON API は次の共通形:
```json
{ "code": 200, "msg": null, "result": <payload>, "ok": true }
```
- `result`: 実データ (型はエンドポイント毎に異なる)
- `code` の主な値:

| code | msg 例 | 意味 |
| --- | --- | --- |
| 200 | null | 成功 |
| 405 | "Invalid field. Please check again." | フィールド不正・必須項目欠如 (例: `globalKeyword` を `catalogIdList` なしで送信) |
| 405 | "Product search error." | 検索固有エラー (例: `pageSize > 100`、`currentPage < 0` 等) |
| 405 | "This product does not exist." | 存在しない productCode/productId |
| 500 | "Invalid request param." | 型不正 (例: `catalogIdList` を文字列で送る) |
| 500 | "Something went wrong on our end..." | サーバ内エラー (実装ミス・認証必要 API への匿名アクセス等) |
| 404 | "The static resource is unavailable. Please refresh the page." | パス間違い |

**HTTPステータスは常に 200**。エラー判定はボディの `code` / `ok` で行う。

**WAF 403**: `<script>`, `' OR '1=1` 等の XSS/SQLi パターンは Nginx/WAF レベルでブロックされ、HTML 403 が返る。ライブラリはユーザー入力を validate して安全な keyword を渡す責務がある。

### ページングの上限
`/ftps/wm/product/query/list` の `pageSize`:
- 100 まで動作
- 200 以上は `result: null` のエラー
- `totalRow` の最大値は実測 **5000** (深いページングは出来ない設計)

### レート制限
20 req を 7 秒 (≈3 req/s) で投げても 200 を返す。ハードな制限は確認できず。良識的に 1-2 req/s 程度に絞っておけば実用上問題ない。

### 文字エンコーディング
- リクエスト/レスポンスは **UTF-8 固定**
- `Accept-Language` は **完全に無視される** (実証済み: 9 言語すべてで同じ英語レスポンス)。言語切替はおそらくフロントエンドの i18n のみ
- 商品仕様 (`paramVOList`) は中国語 (`paramName`/`paramValue`) と英語 (`paramNameEn`/`paramValueEn`) の **両方** を必ず含む

### 通貨
- API レスポンスの価格は常に **USD** 固定 (`currencyType: "USD"`, `currencySymbol: "$"`)
- フロントエンドの通貨切替は単に表示換算だけ。`Accept-Currency` 系のヘッダは効かない
- CLI/ライブラリ実装ではユーザー側で換算する設計が現実的

### 暗号化キーワード `{secret}...`
HAR で時々 `{"keyword": "{secret}04e248e0..."}` という形式の暗号化キーワードが見られるが、これは **SM2 (中国国密 楕円曲線暗号)** によるフィールド暗号化マーカー。フロント JS (`8acbfd4.js` 等) で次の処理を行う:

```javascript
// 略式: "{secret}" + "04" + SM2.doEncrypt(plaintext, publicKey, mode=1)
return "{secret}" + "04" + sm2.doEncrypt(payload, encryptPublicHexKey, 1);
```
- "04" プレフィックスは EC 点の uncompressed form を示す (SM2 P-256)
- 主に `street` (住所) など個人情報フィールドに使われる仕組みだが、検索キーワードでも同じ処理が走るケースあり
- **平文を送れば API は完全に動作する** ため、ライブラリでは無視して OK

---

## 2. カテゴリツリー

LCSC には **カテゴリツリー API が 2 つ** ある。用途が異なるので両方知っておく必要がある。

### `GET /ftps/wm/home/category` — ホーム表示用 (16 トップ)

リクエスト: パラメータなし。
レスポンス (≈330 KB):

```json
{
  "code": 200,
  "result": [
    {
      "categoryId": 17,
      "categoryNameEn": "Integrated Circuits (ICs)",
      "categoryNameCn": "集成电路",
      "parentId": null,
      "hsCode": null,
      "usTaxCode": null,
      "mainCategoryCode": "...",
      "mainCategoryName": "...",
      "productNumber": 474067,
      "childCategoryList": [ { ... 再帰 ... } ]
    },
    ...
  ]
}
```

- **トップカテゴリ 16 個** (categoryId): 5, 6, 8, 10, 11, 12, 13, 15, 16, 17, 18, 28, 30, 32, 34, 35
- 深さは 3~4 階層 (566 leaves, max depth 3)
- **検索 API での `catalogIdList` は このツリーの `categoryId` と同じ ID 空間**
- ホームページ表示用なので「アクティブに販売しているもの」のみ

### `GET /ftps/wm/product/category/tree` — マスター全 40 トップ

```json
{
  "code": 200,
  "result": [
    {
      "categoryId": 2,
      "categoryNameEn": "Adhesives & Sealants",
      "categoryNameCn": "粘合剂与密封剂",
      "enCategoryCode": "0001",
      "enParentCode": "1",
      "childrenList": [ { ... 再帰 ... } ]
    },
    ...
  ]
}
```

- **トップ 40 個** (categoryId): 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 32, 34, 35, 36, 37, 38, 39, 40, 1347, 1357, 1362
- `enCategoryCode` (4 桁ゼロ詰め, "0016"=ICs) と `enParentCode` でフラットに辿れる
- "Office Supplies", "Lab Supplies", "Cleaning & Janitorial" などホーム外カテゴリも含む全マスター
- 子要素キーは `childrenList`（`home/category` は `childCategoryList`）

### `GET /ftps/wm/product/category/all/parent/level?catalogId={id}` — パンくず

指定 catalog の親階層を返す。
```json
{
  "code": 200,
  "result": [
    {"categoryId": "308", "categoryNameEn": "Resistors", "categoryNameCn": "电阻"}
  ]
}
```

### トップ16カテゴリ早見表

| ID | 英名 | 商品数 |
| --- | --- | --- |
| 5  | Cable Assemblies | 305,755 |
| 6  | Cables, Wires | 103,995 |
| 8  | Circuit Protection | 186,523 |
| 10 | Connectors, Interconnects | 2,690,071 |
| 11 | Development Boards, Kits, Programmers | 15,298 |
| 12 | Discrete Semiconductors | 237,261 |
| 13 | Embedded Computers | 3,807 |
| 15 | Hardware, Fasteners, Accessories | 24,133 |
| 16 | Industrial Automation and Controls | 50,655 |
| 17 | Integrated Circuits (ICs) | 474,067 |
| 18 | Isolators | 15,970 |
| 28 | Optoelectronics | 109,389 |
| 30 | Passives | 3,862,510 |
| 32 | Power Supplies | 143,929 |
| 34 | Relays | 45,494 |
| 35 | RF and Wireless | 34,228 |

---

## 3. サジェスト (オートコンプリート)

### `GET /ftps/wm/search/v2/pre?keyword={text}` (推奨)

ユーザーが検索ボックスにタイプするたびに呼ばれる。

レスポンス:
```json
{
  "code": 200,
  "result": [
    {
      "type": "Category",        // Category | Manufacturer | Query | MPN
      "resultList": [
        {
          "key":   "Display Drivers",
          "value": "Integrated Circuits (ICs)|Power Management (PMIC)|Display Drivers",
          "highlight": "<em>Displ</em>ay Drivers"
        }
      ]
    },
    {
      "type": "Manufacturer",
      "resultList": [
        { "key": "Displaytech", "value": "Displaytech", "highlight": "<em>Displ</em>aytech" }
      ]
    },
    {
      "type": "Query",
      "resultList": [
        { "key": "DISPLAY", "value": "DISPLAY", "highlight": "<em>DISPL</em>AY" }
      ]
    },
    {
      "type": "MPN",
      "resultList": [
        { "key": "LM317", "value": "LM317", "highlight": "<em>LM317</em>" }
      ]
    }
  ]
}
```

#### 全タイプ (実証)

| type | 意味 | トリガ例 |
| --- | --- | --- |
| `Category` | カテゴリパス候補 | "Displ" → "Display Drivers" |
| `Manufacturer` | メーカー名 | "YAGEO" → "YAGEO" |
| `Query` | 人気検索ワード | "STM32" → "STM32" |
| `MPN` | メーカー型番完全一致 | "LM317" → "LM317" |

- `value` がカテゴリの場合 `Parent|Sub|Leaf` のパイプ区切りパス
- `highlight` は HTML `<em>` でマッチ部分を強調
- 1 文字キーや 100 文字超キーは `result: []` で 200 を返す
- 空文字や空白は `code: 405` "Invalid field."
- `null` は `code: 500` "Something went wrong..."
- WAF 対象文字 (`<`, `'` 等) は HTTP 403

### `GET /ftps/wm/search/pre?keyword=...` (v1、レガシー)

古いフォーマットのサジェスト。レスポンスが連想配列:
```json
{
  "code": 200,
  "result": {
    "Category": ["Development Boards, Kits, Programmers|Evaluation Boards|..."],
    "MPN":      ["A-MCUP-80030/G", "A-MCU60030/R", ...],
    "Manufacturer": ["Yageo Nexensos", "YAGEO"]
  }
}
```
- ハイライトなし、文字列のみ
- 新規実装は v2 を使うべき

---

## 4. 検索シナリオ判定

### `POST /ftps/wm/search/v3/global`

ユーザーが検索ボタンを押したとき最初に叩かれる。「次にどのページに飛ばすか」を判定する役目で、自身は商品リストを返さない（ただし `exactMatchResult` で 1 件返ることはある）。

リクエスト:
```json
{
  "keyword": "Displayport",
  "secondKeyword": "",       // 2 語目を別フィールドで絞り込み可能
  "brandIdList": [],
  "catalogIdList": [],
  "isStock": false,
  "isAsianBrand": false,
  "isDeals": false,
  "isEnvironment": false
}
```

#### `secondKeyword` の効果 (実証)
- `keyword: "resistor", secondKeyword: "10k"` → totalCount: **11,639**
- `keyword: "resistor 10k", secondKeyword: ""` → totalCount: **9,586**

`secondKeyword` を別フィールドで指定すると、検索エンジンが「2 語目を必須キーワードとして強く扱う」挙動になる。

### scene 全 5 種類 (実証)

| scene | トリガ条件 | フラグ | 返るデータ |
| --- | --- | --- | --- |
| `REDIRECT_PRODUCT_DETAIL` | LCSC コード完全一致 (例: "C475897") | `isToDetail: true` | `tipProductDetailUrlVO` |
| `REDIRECT_BRAND_DETAIL` | ブランド名完全一致 (例: "YAGEO", "Arduino") | `isToBrand: true` | `brandUrlMap.brandId` |
| `FULL_MATCH` | スペック/型番にマッチ (例: "STM32", "Displayport") | `isToCategory: true/null` | `catalogVOS`, `brandVOS`, `topResults`, `exactMatchResult` |
| `PARTIAL_MATCH` | 部分一致・あいまい (改行・特殊文字混じり) | 全 null | `brandVOS` のみ |
| `NO_RESULT` | ヒットなし (1文字、特殊文字、中国語) | 全 null/false | `totalCount: 0 or null` |

空 keyword は `code: 405` "Invalid field." を返す (scene なし)。

#### 各シーンのレスポンス例

##### A) `FULL_MATCH`
```json
{
  "result": {
    "scene": "FULL_MATCH",
    "isToCategory": true,
    "totalCount": 8,
    "brandVOS": [ {"brandId":12773, "brandNameEn":"ADVANTECH", "productNum":5}, ... ],
    "catalogVOS": [ { カテゴリツリー (childCatelogs 再帰) } ],
    "wmCatalogVOS": null,
    "topResults": [
      {
        "catalogId": 960, "catalogNameEn": "Signal Buffers, Repeaters, Splitters",
        "parentId": 259, "parentName": "Interface",
        "level": 3, "productNum": 3,
        "rootCatalogId": 17, "rootCatalogName": "Integrated Circuits (ICs)",
        "relationProductImage": "https://assets.lcsc.com/..."
      }
    ],
    "exactMatchResult": [ /* ★完全一致なら 1 件のフル商品オブジェクト */ ],
    "searchEngineProcess": {
      "preprocessedContent": "Displayport",
      "searchValidWord": "displayport",
      "judgeProcess": "displayport->参数值\r\n",   // 中国語: 何にマッチしたかの説明
      "judgeSuccessType": ["PRODUCT_PARAM"]
    }
  }
}
```

##### B) `REDIRECT_PRODUCT_DETAIL`
```json
{
  "result": {
    "scene": "REDIRECT_PRODUCT_DETAIL",
    "isToDetail": true,
    "tipProductDetailUrlVO": {
      "productCode": "C475897",
      "productModel": "CYPD3120-40LQXI",
      "brandNameEn": "Infineon/CYPRESS",
      "catalogName": "USB Converters"
    }
  }
}
```

##### C) `REDIRECT_BRAND_DETAIL`
```json
{
  "result": {
    "scene": "REDIRECT_BRAND_DETAIL",
    "isToBrand": true,
    "brandUrlMap": { "brandId": "396" }
  }
}
```

##### D) `PARTIAL_MATCH` / `NO_RESULT`
- `PARTIAL_MATCH`: `brandVOS` には候補ブランドが返るが `catalogVOS` は null
- `NO_RESULT`: `totalCount: 0` (or null), `brandVOS: []`, `wmCatalogVOS: []`, `searchEngineProcess.judgeProcess` に中国語で理由

### `judgeSuccessType` の全候補
- `PRODUCT_MODEL`: 製品型番マッチ
- `PRODUCT_PARAM`: スペック値マッチ (例: "DisplayPort" 信号規格)
- `STANDARD`: 標準パッケージ等 (例: "0603")
- `null`: 一般用語 ("capacitor", "resistor" など) でフォールバック

### `judgeProcess` のパターン (中国語)
- `xxx->商品型号` = 製品型番
- `xxx->参数值` = パラメータ値
- `xxx->标准` = 標準パッケージ
- `xxx->文描（完整关键字）` = 全文記述（完全キーワード、ヒット無し時）

### ライブラリ実装フロー
```
1) /ftps/wm/search/v3/global → scene を見る
   - REDIRECT_PRODUCT_DETAIL → tipProductDetailUrlVO.productCode で /ftps/wm/product/detail
   - REDIRECT_BRAND_DETAIL    → brandUrlMap.brandId で /ftps/wm/product/brand/detail/{id}
   - FULL_MATCH               → exactMatchResult があれば即返す、無ければ topResults[0].catalogId で /ftps/wm/product/query/list
   - PARTIAL_MATCH            → brandVOS から候補を提示
   - NO_RESULT                → 「該当なし」表示
```

---

## 5. フィルタ選択肢 (動的属性)

### `POST /ftps/wm/product/query/param/group`

「いまの絞り込み条件下で、どんなフィルタ値が選択可能か」を返す。フィルタを 1 つ選ぶ毎に再度呼ぶ。

リクエスト (最小):
```json
{
  "catalogIdList": [949],
  "paramNameValueMap": {},
  "brandIdList": [],
  "encapValueList": []
}
```
リクエスト (フル):
```json
{
  "keyword": "",
  "globalKeyword": "Displayport",
  "scene": "FULL_MATCH",
  "catalogIdList": [960],
  "brandIdList": [],
  "encapValueList": [],
  "isStock": false,
  "isOtherSuppliers": false,
  "isAsianBrand": false,
  "isDeals": false,
  "isEnvironment": false,
  "paramNameValueMap": {},
  "productArrangeList": []
}
```

レスポンス:
```json
{
  "code": 200,
  "result": {
    "totalCount": 1972,
    "Package":   [ { "name": "QFN-40-EP(6x6)" }, ... ],   // encapValueList で参照
    "Manufacturer": [ { "id": "178", "name": "ADI" }, ... ],
    "Packaging": [ { "name": "Bag-packed" }, { "name": "Tape & Reel (TR)" }, ... ],  // productArrangeList で参照
    "paramNameValueMap": {
      "Applications Function": {
        "paramDetailList": [
          { "name": "Controller", "isRange": false, "standardUnitValue": null, "standardUnitEndValue": null },
          ...
        ],
        "unitList": [],
        "unitConversionMap": {}
      },
      "Voltage - Supply": {
        "paramDetailList": [
          { "name": "900mV",        "isRange": true, "standardUnitValue": "0.9",  "standardUnitEndValue": "0.9" },
          { "name": "900mV~1.1V",   "isRange": true, "standardUnitValue": "0.9",  "standardUnitEndValue": "1.1" }
        ],
        "unitList": ["V", "nV", "uV", "mV", "kV"],
        "unitConversionMap": {"V": 1, "mV": 0.001, "uV": 0.000001, "nV": 1e-9, "kV": 1000}
      },
      "Operating Temperature": {
        "paramDetailList": [{ "name": "-65℃~+150℃", "isRange": true, "standardUnitValue": "-65", "standardUnitEndValue": "150" }],
        "unitList": ["℃"],
        "unitConversionMap": {"℃": 1}
      }
    }
  }
}
```

ポイント:
- `Package` (パッケージ形状) は `encapValueList` で送る
- `Manufacturer` は `brandIdList` で送る ( `id` を使う、英数文字列)
- `Packaging` (リール/箱/トレイ) は `productArrangeList` で送る
- カテゴリ依存の動的属性は `paramNameValueMap` で送る (キー=属性名、値=値の配列)
- `isRange: true` の値は数値範囲を表すので、内部値で範囲フィルタも可能 (ただしフロントは選択肢ベース UI)

### フィルタロジック (実証済み)

| フィルタ | ロジック |
| --- | --- |
| 同じ `catalogIdList[]` 内の複数値 | **OR** (cat=1199 と 1142 → 抵抗 OR コンデンサ) |
| 同じ `brandIdList[]` 内の複数値 | **OR** (YAGEO OR ADI) |
| 同じ `encapValueList[]` 内の複数値 | **OR** (0603 OR 0805) |
| `paramNameValueMap["Key"]` 内の複数値 | **OR** (Tolerance: 1% OR 5%) |
| `paramNameValueMap` の異なるキー間 | **AND** (Tolerance=1% AND Resistance=10k) |
| `catalogIdList` x `encapValueList` x `brandIdList` | **AND** (全部満たすもの) |

つまり「同じ属性内は OR、異なる属性間は AND」という直感的な動作。

---

## 6. 商品リスト (メイン検索結果)

### `POST /ftps/wm/product/query/list`

リクエスト (フル):
```json
{
  "keyword": "",                              // ローカルキーワード (fuzzy 全文)
  "globalKeyword": "Displayport",              // search/v3/global で確定したワード (オプション)
  "scene": "FULL_MATCH",                       // search/v3/global で得た値
  "catalogIdList": [960],                      // カテゴリ ID 配列
  "brandIdList": ["14534"],                    // メーカー ID (文字列)
  "encapValueList": ["TQFN-42(9x3.5)"],        // パッケージ
  "productArrangeList": ["Tape & Reel (TR)"],  // 梱包
  "paramNameValueMap": {                       // 動的属性
    "Type": ["Repeater, isolator"],
    "Data Rate": ["10Gbps"]
  },
  "isStock": false,            // 在庫ありに絞る
  "isOtherSuppliers": false,   // 他社からの取り寄せ含む
  "isAsianBrand": false,       // アジア系メーカー(中華代替品)に絞る
  "isDeals": false,            // セール品に絞る
  "isEnvironment": false,      // RoHS 等環境準拠
  "currentPage": 1,
  "pageSize": 25               // 上限 100、totalRow 上限 5000
}
```

レスポンスエンベロープ:
```json
{
  "code": 200,
  "result": {
    "currPage": 1, "pageRow": 25, "totalPage": 80, "totalRow": 1972,
    "dataList": [ { 商品オブジェクト }, ... ]
  }
}
```

#### 商品オブジェクト (主要フィールド)

| フィールド | 型 | 備考 |
| --- | --- | --- |
| `productId` | int | 内部 ID |
| `productCode` | str | LCSC 部品コード ("C475897") |
| `productModel` | str | メーカー型番 ("CYPD3120-40LQXI") |
| `productNameEn` | str/null | 商品名（英）|
| `productIntroEn` | str | 1 行サマリー説明 ("Repeater, isolator DisplayPort ... RoHS") |
| `productDescEn` | str/null | 拡張説明 |
| `brandId` | int | メーカー ID |
| `brandNameEn` | str | メーカー名 |
| `catalogId` | int | 末端カテゴリ ID |
| `catalogName`, `parentCatalogName` | str | カテゴリ名 (英) |
| `firstWmCatalogId` ~ `sixthWmCatalogId` | int | 1~6 階層分のカテゴリ ID |
| `firstWmCatalogNameEn` ~ `sixthWmCatalogNameEn` | str | 階層名 |
| `wmCatalogId`, `wmCatalogNameEn` | int/str | 表示用カテゴリ |
| `catalogCode`, `parentCatalogCode` | str | 階層コード (`011727232` 形式) |
| `encapStandard` | str | パッケージ ("TQFN-42(9x3.5)") |
| `productArrange` | str | 梱包 ("Tape & Reel (TR)") |
| `productUnit`, `minPacketUnit` | str | 単位 ("Piece"/"Reel"/"Tray") |
| `minPacketNumber` | int | 最小パッケージング数量 |
| `minBuyNumber`, `maxBuyNumber` | int | 購入数量制約 (-1 は無制限) |
| `split` | int | 分割可能数 |
| `weight`, `productWeight`, `foreignWeight` | float | 重量 (kg / 別単位) |
| `stockNumber` | int | 合計在庫 |
| `stockJs`, `stockSz`, `wmStockHk` | int | 倉庫別在庫 (江蘇/深圳/香港) |
| `domesticStockVO` | object | `{total, shipImmediately, ship3Days}` (国内倉庫) |
| `overseasStockVO` | object | 同上 (海外倉庫) |
| `productPriceList[]` | array | ladder 価格テーブル (下記) |
| `productImageUrl` | str | 96x96 サムネ URL |
| `productImageUrlBig` | str | 900x900 大画像 URL |
| `productImages[]` | str[] | 全角度の画像 (front/back/blank...) |
| `pdfUrl` | str | データシート PDF 直 URL |
| `pdfLinkUrl` | str/null | (メーカー公式 URL に飛ぶ場合あり) |
| `url` | str | 商品詳細ページ URL |
| `eccn` | str | 米国輸出規制番号 ("EAR99" 等) |
| `isHasBattery`, `isEnvironment`, `isHot`, `isPreSale`, `isReel`, `isDiscount`, `isAsianBrand`, `isMro` | bool | 各種フラグ |
| `isShowForeignPrice`, `isRealPrice`, `isForeignOnsale`, `isForeignDisplay` | bool | 表示フラグ |
| `productLadderPrice`, `ladderDiscountRate` | obj/null | 階層割引情報 |
| `hasThirdPartyStock` | bool | 三方在庫の有無 |
| `productKeyAttributes` | obj/null | 主要属性ハイライト (一覧表示用) |
| `*Highlight` フィールド群 | str/null | キーワードマッチをハイライトした HTML |
| `paramVOList`, `paramPOList` | array/null | リストでは通常 null、商品詳細でフル |

#### `productPriceList[]` (ladder pricing)

```json
[
  { "ladder": 1,    "productPrice": "5.2607", "usdPrice": 5.2607, "currencyPrice": 5.2607, "currencySymbol": "$",
    "discountRate": "1", "isForeignDiscount": null, "ladderLevel": null,
    "discountPrice": "5.2607", "extPrice": "5.26", "isRealOff": false },
  { "ladder": 10,   ... },
  { "ladder": 100,  ... },
  { "ladder": 1000, ... }
]
```
- `ladder` = その価格が適用される最小数量。10 個以上で 4.06、100 個以上で 2.72、というふうに段階的に下がる
- 価格は文字列と数値の両方で同梱 (`productPrice` がフォーマット済み文字列、`usdPrice` が数値)
- `extPrice` = ladder 数量を掛けた合計 ("271.93" = 100 × 2.7193)

#### キーワードの挙動 (実証)
| 入力 | 結果 |
| --- | --- |
| `keyword: "100k"`, catalog 空 | totalRow=5000 (上限。100k Ω 抵抗が大量) |
| `keyword: "100k"`, catalog `[17]` (ICs) | totalRow=0 (IC に "100k" は無いため) |
| `keyword: "C475897"` (LCSC code) | totalRow=11 (部分一致で C4758979 等も拾う) |
| `keyword: "CYPD3120-40LQXI"` (mfg model) | totalRow=2 (完全一致 + バリアント1) |
| `keyword: ""`, `globalKeyword: "resistor"`, catalog 空 | **エラー 405** "Invalid field" |

→ `globalKeyword` は **必ず `catalogIdList` と組み合わせる**。フリーキーワード単独検索なら `keyword` を使う。

### ページング/ソート上限 (実証)

| 項目 | 値 |
| --- | --- |
| `pageSize` 最大 | **100** (101 以上は code 405 "Product search error.") |
| `currentPage` 最大 | **totalPage** (5000/pageSize) まで。`-1` や巨大値はエラー |
| `currentPage=0` | エラーではないが 0 件返る |
| `totalRow` 最大 | **5000** (それ以上の検索結果は得られない設計) |
| ★ 5000 を超える検索 | 不可能。`catalogIdList`/`encapValueList`/`paramNameValueMap` で絞り込む必要 |

### `sortField` の全有効値 (実証)

| sortField | sortType | 動作 |
| --- | --- | --- |
| `price` | asc/desc | 価格順 |
| `stock` | asc/desc | 在庫数順 |
| `brand` | asc/desc | ブランド名順 |
| `model` | asc/desc | 製品型番順 |
| `encapStandard` | asc/desc | パッケージ順 |
| `productArrange` | asc/desc | 梱包順 |
| ~~`popularity`~~ | -    | **無視** (デフォルト順に戻る) |
| ~~`sales`~~ | -    | **無視** |
| ~~`createTime`~~ | -    | **無視** |
| ~~`updateTime`~~ | -    | **無視** |

---

## 7. 商品詳細

### `GET /ftps/wm/product/detail?productCode=...&productId=...` ★推奨

**HTML パース不要の JSON API**。`productCode` と `productId` の **両方** を必ず指定する (片方だと "This product does not exist." エラー)。

```
GET https://wmsc.lcsc.com/ftps/wm/product/detail?productCode=C475897&productId=482344
```

レスポンスは下記の `webData` と完全に同じ 62 フィールドが直接 `result` に入る:
```json
{
  "code": 200,
  "result": {
    "productId": 482344,
    "productCode": "C475897",
    "productModel": "CYPD3120-40LQXI",
    "brandId": 199,
    "brandNameEn": "Infineon/CYPRESS",
    "catalogId": 949,
    "catalogName": "Interface Controllers",
    "parentCatalogList": [...],
    "encapStandard": "QFN-40-EP(6x6)",
    "productPriceList": [...],
    "stockNumber": 0,
    "domesticStockVO": {...},
    "overseasStockVO": {...},
    "productImages": [...],
    "pdfUrl": "https://datasheet.lcsc.com/...",
    "paramVOList": [...],
    "htsMap": {...},
    "eccn": "EAR99",
    ...
  }
}
```

`productId` は `/ftps/wm/product/query/list` のレスポンスにある各商品の `productId` フィールドから取得する (検索 → 詳細 の 2 段階フロー)。検索でヒットしないとき (LCSC コードだけ知っている場合) は次の HTML ベースを使う。

### `GET https://www.lcsc.com/product-detail/{productCode}.html` (代替)

Next.js ページ。HTML 内の `<script id="__NEXT_DATA__">` に **完全な商品データが JSON で埋め込まれている** ので、API のように扱える。`productId` 不要で `productCode` だけで動作する。

```html
<script id="__NEXT_DATA__" type="application/json">
{"props":{"pageProps":{"webData":{...}, "overviewData":{...}, ...}}, ...}
</script>
```

両 API は同じ `webData` 構造を返す。HTML 経由は **重い** (HTML 660 KB + JSON 380 KB) が **productCode 1 つで取れる**、JSON 経由は **軽い** が `productId` も必要。

廃番/存在しない productCode のとき:
- JSON API: `code: 405, msg: "This product does not exist."`
- HTML 経由: `pageProps.dataIsNull: true`

### `props.pageProps` の主要構造

| キー | 型 | 概要 |
| --- | --- | --- |
| `webData` | object | 商品の構造化データ (リスト API と同じ schema + 詳細) |
| `overviewData` | object | 商品の長文説明 |
| `catalogList` | array | カテゴリツリー (sidebar 用) |
| `parentCatalogList` | array (webData 内) | パンくず用カテゴリ |
| `hotList` | array | 関連/おすすめ商品 |
| `tdkData` | object/null | SEO 用 (title, keywords, description) |
| `locale` | str | "en" 等 |
| `dataIsNull` | bool | データ取得失敗時 true |

### `webData` (商品本体)

リスト API の商品オブジェクトと **同じ 62 フィールドの schema** に加え、以下が **詳細ページ専用**:

- `paramVOList[]`: 商品仕様（スペック）リスト ★重要
- `htsMap`: 国別 HS コード (関税分類)
- `productKeyAttributes`: 主要属性
- `currencyType`, `currencySymbol`: 通貨情報

#### `paramVOList[]` (商品スペック)
```json
[
  {
    "paramCode": "param_33889",
    "paramName": "功能特性",                  // 中国語名
    "paramNameEn": "Features",                  // 英名
    "paramValue": "内置时钟发生器;FIFO缓冲;低功耗模式;唤醒功能",
    "paramValueEn": "Built-in clock generator;FIFO buffer;Low-power mode;Wake-up function",
    "paramValueEnForSearch": null,
    "isMain": false,           // 主要パラメータか (一覧表示用)
    "sortNumber": 1,
    "sort": 4                  // 表示順
  }
]
```

複数値は `;` で連結。

#### `htsMap` (関税分類)
```json
{
  "BR": "85423999", "TARIC": "8542399000", "IN": "85423900",
  "CN": "8542399000", "MX": "8542.39.99",  "CA": "8542390000",
  "US": "8542390001"
}
```

### `overviewData` (HTML 経由のみ)

`product/detail` API には含まれない。`product-detail/{code}.html` 経由の `pageProps.overviewData` でのみ取れる。
```json
{
  "productNameEn": "USB Type-C Port Controller",
  "productIntroEn": "EZ-PD CCG3 is a highly integrated USB Type-C controller...",
  "pdfApplicationAreasEn": null,
  "productFeaturesEn": "- Integrated USB Power Delivery 3.0 support\n- Integrated USB-PD BMC transceiver\n..."
}
```
PDF データシートから抽出された機能リストと長文説明。**商品によって全部 null** のケースも多い (受動素子は基本 null、IC/MCU/センサは充実)。

### カテゴリ別 webData の差異 (実証)

`webData` の **62 フィールドは商品種別に依らず固定**。中身が変わるだけ:

| カテゴリ | productNameEn | paramVOList 数 | isCableCategory | isMro |
| --- | --- | --- | --- | --- |
| MCU (STM32F103) | "Medium-density performance line..." | 11 | false | false |
| Resistor 0402 | "RES 10kΩ ±1% 62.5mW 0402" | 7 | false | false |
| Cable Assembly | "" | 3 | false | **true** |
| Coax Cable | "" | 0 | false | **true** |
| Circuit Protection | "" | 0 | false | **true** |
| LED | "LED EMERALD GREEN..." | 14 | false | false |

- `isMro: true` (Maintenance/Repair/Operations) は配線材・ハードウェア・MRO 用品
- `isCableCategory` は実測で常に false (LCSC ではほぼ使われていないフィールドかも)
- `paramVOList` は 0〜14 個。受動素子・ケーブルは少なく、MCU/LED は多い

---

## 8. データシート (PDF)

### URL パターン

| パターン | 中身 |
| --- | --- |
| `https://datasheet.lcsc.com/datasheet/pdf/{hash32}.pdf?productCode={C-code}` | **★ PDF 直接ダウンロード** |
| `https://www.lcsc.com/datasheet/{C-code}.pdf` | PDF ではなく PDF.js ビューワを含む HTML ページ |

- `hash` は MD5/SHA1 風 32 文字 hex (例: `84794a12d4f4993a790a768670f430d8`)
- `hash` の入手元は商品詳細の `webData.pdfUrl` または商品リストの `pdfUrl`
- `?productCode=...` クエリは無くてもダウンロード可能 (アクセス計測用)
- 認証/Cookie 不要、`Referer` 不要、`User-Agent` のみ事実上必要
- Content-Type: `application/pdf`、PDF magic `%PDF` を含む

```python
# 取得例
import httpx
r = httpx.get(
    'https://datasheet.lcsc.com/datasheet/pdf/84794a12d4f4993a790a768670f430d8.pdf',
    params={'productCode': 'C475897'},
    headers={'User-Agent': 'Mozilla/5.0 ... Chrome/148'},
)
open('datasheet.pdf', 'wb').write(r.content)
```

### `pdfLinkUrl` フィールド
一部商品では `pdfLinkUrl` がメーカー公式サイトの PDF URL を指す。LCSC の hash と並行して 2 経路ある。

実例 (RF 半導体 cat 1435):
- `pdfUrl: https://datasheet.lcsc.com/datasheet/pdf/...8b5a68ee...pdf?productCode=C3289369`
- `pdfLinkUrl: https://www.nxp.com.cn/docs/en/data-sheet/MMRF1014N.pdf`

LCSC が PDF をホスティングできていない一部商品では:
- `pdfUrl == pdfLinkUrl` (両方ともメーカー URL を指す)

### 画像 URL のサイズ (実証)

`https://assets.lcsc.com/images/lcsc/{SIZE}/{date}_{Brand}-{Model}_{Code}_{view}.jpg`

`{SIZE}` の有効値:
- `96x96` (200 OK, ~1 KB) — サムネ
- `224x224` (200 OK, ~3 KB) — 中サイズ
- `900x900` (200 OK, ~24 KB) — 大サイズ

それ以外 (`300x300`, `450x450`, `1200x1200`, etc.) は **403 Forbidden**。3 サイズのみサポート。

`{view}` の値:
- `front`: 正面
- `back`: 裏面
- `blank`: 印字なし背景

`productImages[]` は通常 1〜3 枚 (`front`, `back`, `blank`)。

---

## 9. ブランド (メーカー) 情報

### `GET /ftps/wm/product/brand/detail/{brandId}`

ブランドの公開情報を返す。`brandId` は商品オブジェクトの `brandId` フィールド、検索の `brandVOS[].brandId` 等から取得。

```json
{
  "code": 200,
  "result": {
    "brandId": 199,
    "brandNameEn": "Infineon/CYPRESS",
    "brandImageUrl": "https://assets.lcsc.com/images/manufacturer/199.jpg",
    "companyIntroEn": "Cypress Semiconductor - Cypress targets innovative markets...",
    "brandLevel": "internation",
    "isAuthorizedBrand": false,
    "isAsianBrand": null,
    "catalogVOS": [
      {
        "catalogId": 11, "catalogNameEn": "Development Boards, Kits, Programmers",
        "parentId": 1, "level": 1, "isLeaf": false,
        "childCatelogs": [ ... ]
      },
      ...
    ]
  }
}
```

#### フィールド説明

| フィールド | 説明 |
| --- | --- |
| `brandId` | ブランド数値ID |
| `brandNameEn` | 英語名 |
| `brandImageUrl` | ロゴ画像 (`/images/manufacturer/{brandId}.jpg`) |
| `companyIntroEn` | 会社概要 (英、長文) |
| `brandLevel` | `"internation"` (国際), `"tai"` (台湾), 他に `"cn"`/`"domestic"` 等が予想される |
| `isAuthorizedBrand` | LCSC が正規代理店か (実例ではほぼ false) |
| `isAsianBrand` | アジア系メーカーフラグ (`true` / `null`) |
| `catalogVOS` | そのブランドが扱う catalog 階層 (検索フィルタの brandVOS と同形式) |

#### `brandLevel` 実測例
- `199` Infineon/CYPRESS → `internation`
- `100` TI → `internation`
- `396` YAGEO → `tai`
- `178` ADI → `internation`
- `1290` Arduino → `internation`

---

## 9. サードパーティ流通在庫

LCSC が直接在庫を持たないが、提携代理店 (Waldom 等) 経由で取り寄せ可能な商品の検索。

### `POST /ftps/wm/search/third`

#### A) キーワード検索版
```json
{ "currentPage": 1, "pageSize": 10, "keyword": "Displayport",
  "sortField": "price",       // 任意。stock | price | brand | model | encapStandard | productArrange
  "sortType": "asc" }         // asc | desc
```

レスポンス商品オブジェクトの追加フィールド:
| フィールド | 例 | 説明 |
| --- | --- | --- |
| `productSource` | "waldom" | 実サプライヤー名 |
| `supplyChannelType` | "lc_order" | 購買経路 |
| `productCodeManufacturer` | "47271-1004" | メーカー型番 |
| `lcOrderBrandNameEn` | "MOLEX" | ブランド |
| `vendorCode` | "G12640" | 仕入先コード |
| `batchNumber`, `batchNumberEn` | "17+" | 製造ロット |
| `placeOfOrigin` | "USA" 等 | 原産地 |
| `deliveryTimeWayDays` | [3, 5] | 配送日数 (min, max) |
| `isPriceFirst`, `isStockFirst`, `isDeliveryTimeFirst` | bool | 検索ランキング用 |

#### B) 単一商品の三方在庫
```json
{ "currentPage": 1, "pageSize": 3, "productCode": "C475897", "from": "detail" }
```

レスポンスは同じ schema。詳細ページの「他で買う」セクションで使用。

### `GET /ftps/wm/search/has/third/stock?productCode=C475897`
単一 boolean が返る:
```json
{ "code": 200, "result": true, "ok": true }
```

---

## 10. その他のユーティリティ API

### `POST /ftps/wm/discount/product/search/list`
ホームページの「Hot/Discount」ピックアップ商品取得。
```json
{ "currentPage": 1, "pageSize": 16, "isHot": 1 }
```

### `GET /wmsc/home/currency/get`
サポートする通貨リスト (USD/CNY/EUR/HKD)。

### `GET /wmsc/home/language/config`
9 言語: English, 繁體中文, Deutsch, Italiano, Français, Polski, Español, Português, 한국어。

### `GET /wmsc/country/data/version`
バージョン文字列 (`"20260527091725"`)。フロントエンドキャッシュ無効化用。

### `GET /wmsc/country/data/load`
全国家/省コードのマスター (郵便/住所選択用)。各国に `provinceList[]`。

```json
{
  "result": {
    "version": "20260527091725",
    "countryDataList": [
      {
        "countryCode": "AX", "countryNameEn": "Åland Islands", "countryNameCn": "奥兰",
        "enabled": true,
        "provinceList": [
          { "provinceCode": "BR", "provinceNameEn": "Brändö", "provinceNameCn": "Brändö" },
          ...
        ]
      },
      ...
    ]
  }
}
```

### `GET /ftps/wm/home/popular/products`
人気商品 (常時 18 件)。検索結果より少ないフィールド数。
```json
{
  "result": [
    {
      "productCode": "C293525",
      "productModel": "430250600",
      "brandNameEn": "MOLEX",
      "catalogId": ..., "catalogNameEn": "Housings (Wire To Board / Wire To Wire )",
      "productImageUrl": "https://assets.lcsc.com/images/lcsc/224x224/...",
      "productPriceList": [...], "minPacketNumber": ..., "stockNumber": ...,
      "productLadder": 5, "productLadderPrice": "0.1039",
      "lastProductLadder": ..., "lastProductLadderPrice": ..., "lastLadderDiscountRate": ...,
      "ladderDiscountRate": ..., "brandId": ..., "currencyType": "USD",
      "currencySymbol": "$", "currencyPrice": ...
    }
  ]
}
```

### `GET /ftps/wm/home/index/recommend`
ホームページの「Deals / Hot / FlashSale」状態フラグと広告ポジション情報。
```json
{
  "result": {
    "grayKeyword": ..., "grayKeywordType": ..., "grayKeywordId": ...,
    "adPositionTitle": ..., "adPositionRecommendMap": {...},
    "isDealsOpen": ..., "dealsFrontName": ...,
    "isDiscount": ..., "isHot": ..., "isFlashSale": ...
  }
}
```

### `POST /ftps/wm/discount/product/search/list`
ホームの割引/ホット商品リスト。
```json
{ "currentPage": 1, "pageSize": 16, "isHot": 1, "sortField": "price", "sortType": "asc", "catalogIdList": [17] }
```
- `isHot: 1` → ホット商品 (~1046 件)
- `isHot: 0` → 通常割引商品 (5000 件上限)
- `catalogIdList` で絞り込み可能
- レスポンスは `/ftps/wm/product/query/list` と同じ構造

### `POST /ftps/wm/discount/product/search/param/group`
割引商品で利用できるフィルタ群 (`Category`, `Manufacturer`)。

```json
{
  "result": {
    "totalCount": 143051,
    "Category": [ {"id":"1382", "name":"AC DC Configurable Power Supply Modules"}, ... ],
    "Manufacturer": [ {"id":..., "name":...}, ... ]
  }
}
```

### `GET /mcrm/marketing/query/content?positionList=...`
マーケコンテンツ (バナー/プロモ等) を position 別に取得。`positionList` には `component_header` 等。

### `GET /mcrm/home/top/notice`
ヘッダー上部の通知バー。通常は全フィールド null。

### `GET /mcrm/tdk/list?path=/...`
SEO 用の Title/Description/Keywords (TDK)。実測ではほぼ空配列。

### 非実装/無視推奨
- `monitor.lcsc.com/monitor`: テレメトリ送信先 (無視)
- `sentry.lcsc.com/api/*/envelope/`: Sentry エラー報告 (無視)
- `wmsc.lcsc.com/wmsc/customer/track`: 行動トラッキング (無視)
- `wmsc.lcsc.com/wmsc/login/user/info`, `passport.lcsc.com/checkLogins`: ログイン状態 (無認証アクセスでは無視)

---

## 11. エラーレスポンス & WAF

API 共通: HTTP は基本 200、ボディの `code`/`ok` で判定。

### コード表
| `code` | 例 msg | 意味 / トリガ |
| --- | --- | --- |
| 200 | null | 成功 |
| 405 | "Invalid field. Please check again." | 必須フィールド欠如、`globalKeyword` を `catalogIdList` 無しで投げる、空 keyword 等 |
| 405 | "Product search error." | 検索固有 (`pageSize>100`, `currentPage<0`, missing currentPage/pageSize 等) |
| 405 | "This product does not exist." | 存在しない productCode/productId (`product/detail`) |
| 404 | "The static resource is unavailable. Please refresh the page." | パス不正 (`brand/detail/` に id 無し等) |
| 500 | "Invalid request param." | 型エラー (`catalogIdList: "949"` を文字列で渡す等) |
| 500 | "Something went wrong on our end..." | 内部エラー or 認証必要 API への匿名アクセス |

形式:
```json
{ "code": 405, "msg": "Invalid field. Please check again.", "result": null, "ok": false }
```

### WAF (Nginx 403)
次のパターンは HTTP 403 + HTML を返す:
- `<script>` / `</script>`
- `' OR '1=1` / SQL注入風文字列
- 一部の `&`, `;` 等の組み合わせ

ライブラリはユーザー入力を sanitize (`<`, `>`, `'`, `;` 等を除去 or escape) してから API に渡すべき。

### 安全な入力例 (実証で 200 を返す)
- 改行/タブ込み (`"\n\t\rmcu"`) → `scene=PARTIAL_MATCH`
- 絵文字 (`"💻chip"`) → `scene=FULL_MATCH` (絵文字は無視される)
- 1000 文字長キーワード → `scene=NO_RESULT`
- 中国語 (`"抵抗"`) → `scene=NO_RESULT` (API は英語データのみ)
- 単位記号 (`"Ω"`) → 空 result

---

## 12. 解明済みだった項目 (旧「不明点」の解決状況)

| 項目 | 解明状況 |
| --- | --- |
| **暗号化キーワード** `{secret}...` | **SM2 (中国国密楕円曲線暗号)** で `payload = "04" + sm2.doEncrypt(plaintext, pubKey, 1)`。フロント JS `8acbfd4.js` で確認。**平文でも完全動作** するので実装上不要 |
| **`scene` の全候補** | 5 種類確認: `FULL_MATCH`, `REDIRECT_PRODUCT_DETAIL`, `REDIRECT_BRAND_DETAIL`, `PARTIAL_MATCH`, `NO_RESULT` |
| **`isToBrand: true`** | `scene=REDIRECT_BRAND_DETAIL` で `brandUrlMap.brandId` が返る (例: "YAGEO" → 396) |
| **5000 件上限突破** | **不可**。LCSC 設計上の制約。フィルタ追加で 5000 以下に絞るしかない |
| **国別価格・通貨** | API は USD 固定。`accept-language` も無視。フロントの i18n 換算のみ |
| **言語切替** | `Accept-Language` は完全に無視される。9 言語のレスポンスはすべて英語 |
| **未知エンドポイント** | フロント Nuxt チャンクから 173 個発見。`/ftps/wm/product/detail` 等が JSON 直接取得を提供 |
| **`productKeyAttributes`** | 短い属性要約文字列 (例: "RES 10kΩ ±1% 62.5mW 0402"). 一部商品で non-null |
| **`pdfLinkUrl`** | メーカー公式 PDF URL。LCSC が PDF を取り込めない商品では `pdfUrl == pdfLinkUrl` |
| **画像サイズ** | `96x96`, `224x224`, `900x900` の 3 種類のみ (それ以外は 403) |

## 13. 残された調査余地 (低優先)

1. **正規ログイン後の API**: カート (`/wmsc/cart/...`), 注文 (`/wmsc/authn/order/...`), 見積もり (`/wmsc/authn/quote/...`) — 検索ライブラリには不要だが、E コマース統合に必要なら別途調査
2. **`isAuthorizedBrand: true` のサンプル**: 実例見つからず。LCSC 正規代理店ブランドは現在ほぼ無い？
3. **`brandLevel` の全列挙**: `internation`, `tai` のみ確認。他に `cn` (中国), `domestic` 等が予想されるが未取得
4. **BOM/Compare/共有リンク**: `product/bom/get`, `product/compare`, `product/view/link/global` の正しいリクエスト形式は不明 (内部状態が必要かも)
5. **`/wmsc/product/ladder/price`**: 階層価格の専用 API。正しい呼び出し形式不明 (おそらく認証必要)
