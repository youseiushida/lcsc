"""``lcsc.utils.sanitize`` のテスト。"""
from __future__ import annotations

import pytest

from lcsc.utils.sanitize import is_wAF_dangerous, sanitize_keyword


@pytest.mark.parametrize(
    "kw,expected",
    [
        ("STM32F103", False),
        ("Resistor 10k 0603", False),
        ("0.1uF X7R", False),
        ("CYPD3120-40LQXI", False),
        # XSS
        ("<script>alert(1)</script>", True),
        ("<SCRIPT>", True),
        ("<iframe src=x>", True),
        ("javascript:void(0)", True),
        # SQLi
        ("' OR '1'='1", True),
        ("UNION SELECT * FROM users", True),
        ("DROP TABLE products", True),
    ],
)
def test_is_dangerous(kw, expected):
    assert is_wAF_dangerous(kw) is expected


def test_sanitize_strict_removes_special_chars():
    assert sanitize_keyword("<script>alert</script>", strict=True) == "scriptalert/script"
    assert sanitize_keyword("a;b;c", strict=True) == "abc"
    assert sanitize_keyword("'foo'", strict=True) == "foo"


def test_sanitize_keeps_safe_chars():
    assert sanitize_keyword("Resistor 10kΩ ±1% 0603") == "Resistor 10kΩ ±1% 0603"
    assert sanitize_keyword("STM32F103C8T6") == "STM32F103C8T6"
    assert sanitize_keyword("0.1uF") == "0.1uF"
    # 漢字も通る
    assert sanitize_keyword("抵抗") == "抵抗"


def test_sanitize_non_strict_masks_only_patterns():
    # non-strict は dangerous パターンだけ抜き、その他の '<' 等は残す
    out = sanitize_keyword("foo<script>bar", strict=False)
    # `<script` がマッチ → "foo>bar" (残った > と bar)
    assert "<script" not in out
    assert "bar" in out
    # XSS でない通常の `<hello>` は残る
    out = sanitize_keyword("just <hello>", strict=False)
    assert out == "just <hello>"


def test_sanitize_trims_whitespace():
    assert sanitize_keyword("   STM32  ") == "STM32"
