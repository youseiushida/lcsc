"""WAF (Nginx) 回避用の入力サニタイザ。

LCSC API のフロントの Nginx WAF は ``<script>``, ``' OR '1=1`` などの XSS/SQLi 風文字列を
**HTTP 403** で弾く。ライブラリは利用者の入力を渡す前にこれらを除去する。

実証によるトリガ:
- ``<script>``, ``</script>``  → 403
- ``' OR '1=1``                 → 403 (実際は body エラーになる前に切断)
- 改行・タブ・絵文字            → 200 OK (WAF 通過)
"""
from __future__ import annotations

import re

# WAF が弾く可能性の高い文字 (実証 + 一般的な OWASP CRS パターン)
_DANGEROUS_PATTERN = re.compile(
    r"""(
        <\s*script               # <script
      | <\s*/\s*script           # </script
      | <\s*iframe
      | javascript\s*:
      | \bunion\s+select\b
      | \bselect\s+.*\s+from\b
      | \bdrop\s+table\b
      | \bor\s+'?\d+'?\s*=\s*'?\d+
      | '\s*or\s*'1'\s*=\s*'1
      | --\s*$
    )""",
    re.IGNORECASE | re.VERBOSE,
)


def is_wAF_dangerous(keyword: str) -> bool:
    """``keyword`` が WAF にブロックされる可能性が高いかを判定。

    完全な保証は無いが、実証で 403 を返すパターンを検出する。

    >>> is_wAF_dangerous("STM32F103")
    False
    >>> is_wAF_dangerous("<script>alert(1)</script>")
    True
    >>> is_wAF_dangerous("' OR '1'='1")
    True
    """
    return bool(_DANGEROUS_PATTERN.search(keyword))


def sanitize_keyword(keyword: str, *, strict: bool = True) -> str:
    """入力 ``keyword`` から WAF を発火する文字を除去する。

    :param keyword: 利用者が渡した検索キーワード
    :param strict: ``True`` で危険文字 (`<`, `>`, `'`, `"`, `;`) を全削除。
                   ``False`` で WAF 既知パターンのみマスク
    :return: サニタイズ済みキーワード (空白で trim 済み)

    >>> sanitize_keyword("STM32F103")
    'STM32F103'
    >>> sanitize_keyword("<script>alert(1)</script>")
    'scriptalert(1)/script'
    >>> sanitize_keyword("' OR '1'='1")
    ' OR 11'
    >>> sanitize_keyword("Resistor 10kΩ ±1% 0603")
    'Resistor 10kΩ ±1% 0603'
    """
    if strict:
        cleaned = re.sub(r"""[<>'";]""", "", keyword)
    else:
        cleaned = _DANGEROUS_PATTERN.sub("", keyword)
    return cleaned.strip()
