"""LCSC API のドメイン別モジュール。

各 API クラスは ``LcscClient`` のインスタンスを受け取り、低レベルの ``request_json`` を呼ぶ
高レベル sync ラッパー。利用者は ``client.suggest`` などのプロパティ経由で取得する。
"""
