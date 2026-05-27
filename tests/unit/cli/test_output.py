"""``lcsc.cli.output`` フォーマッタ。"""
from __future__ import annotations

import io
import json
import sys

from pydantic import BaseModel

from lcsc.cli.output import _to_jsonable, print_json


def test_to_jsonable_pydantic():
    class M(BaseModel):
        x: int
        y: str
    assert _to_jsonable(M(x=1, y="z")) == {"x": 1, "y": "z"}


def test_to_jsonable_nested():
    class M(BaseModel):
        z: int
    out = _to_jsonable({"a": [M(z=1), M(z=2)], "b": (1, 2)})
    assert out == {"a": [{"z": 1}, {"z": 2}], "b": [1, 2]}


def test_print_json_emits_single_line(capsys):
    print_json({"a": 1, "b": [1, 2]})
    captured = capsys.readouterr()
    parsed = json.loads(captured.out)
    assert parsed == {"a": 1, "b": [1, 2]}


def test_print_json_unicode_preserved(capsys):
    print_json({"name": "抵抗 Ω"})
    out = capsys.readouterr().out
    assert "抵抗" in out
    assert "Ω" in out
