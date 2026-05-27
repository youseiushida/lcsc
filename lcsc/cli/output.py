"""出力フォーマッタ。

原則 2 (Structured, parseable output):
- stdout: データ
- stderr: 診断 (エラー、ヒント、進捗)
- ``--json`` で機械可読、無いと rich でテーブル/ツリー
- 非 TTY 時は ANSI/カラー自動抑制

原則 5 (Bounded responses):
- list 表示時に truncation ヒントを stderr に出す
"""
from __future__ import annotations

import json
import sys
from typing import Any, Iterable, Sequence

from pydantic import BaseModel
from rich.console import Console
from rich.table import Table
from rich.tree import Tree

def _make_console(file) -> Console:
    """非 TTY 時は装飾 OFF + 折り返し無効 (機械可読パイプ / CI で確実に grep できる)。"""
    is_tty = file.isatty()
    return Console(
        file=file,
        force_terminal=is_tty,
        no_color=not is_tty,
        highlight=False,
        # 非 TTY 時は実質無限幅にして rich の自動折り返しを抑制
        # (file:<path> のような token が改行で割れて grep を壊さないように)
        width=None if is_tty else 10_000,
        soft_wrap=not is_tty,
    )


def stdout_console() -> Console:
    """毎回 ``sys.stdout`` から新規に生成 (CliRunner で stream が差し替わるため)。"""
    return _make_console(sys.stdout)


def stderr_console() -> Console:
    return _make_console(sys.stderr)


def _to_jsonable(obj: Any) -> Any:
    """pydantic / dataclass / 普通の Python 値を JSON 化可能に。"""
    if isinstance(obj, BaseModel):
        return obj.model_dump(by_alias=False, mode="json", exclude_none=False)
    if isinstance(obj, dict):
        return {k: _to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_to_jsonable(v) for v in obj]
    return obj


def print_json(payload: Any) -> None:
    """``--json`` モード用: stdout に JSON 1 行 (改行付き) で出す。"""
    print(json.dumps(_to_jsonable(payload), ensure_ascii=False, default=str))


def print_error(message: str, *, hint: str | None = None) -> None:
    """stderr にエラー出力。原則 3: 有効値・修正方法を ``hint`` に。"""
    console = stderr_console()
    console.print(f"[bold red]error:[/bold red] {message}")
    if hint:
        console.print(f"[dim]hint:[/dim] {hint}")


def print_warning(message: str) -> None:
    stderr_console().print(f"[bold yellow]warning:[/bold yellow] {message}")


def print_info(message: str) -> None:
    """進捗等の補助情報は stderr (stdout データを汚染しない)。"""
    stderr_console().print(f"[dim]{message}[/dim]")


def print_truncation_hint(*, shown: int, total: int, flag_hint: str = "--limit") -> None:
    """list 系の truncation 通知 (原則 5)。"""
    if total > shown:
        stderr_console().print(
            f"[dim]showing {shown}/{total}. "
            f"Use `{flag_hint}=N` to show more, `--all` to fetch everything.[/dim]"
        )


# ---------------------------------------------------------------------------
# テーブル / ツリー (rich)
# ---------------------------------------------------------------------------


def print_table(
    rows: Sequence[dict[str, Any] | BaseModel],
    *,
    columns: list[str] | None = None,
    title: str | None = None,
) -> None:
    """rich テーブル出力 (人間向け)。``columns`` 省略時は first row のキーを採用。"""
    console = stdout_console()
    if not rows:
        console.print("[dim](no rows)[/dim]")
        return

    def _row_dict(r: Any) -> dict[str, Any]:
        return r.model_dump(by_alias=False) if isinstance(r, BaseModel) else dict(r)

    first = _row_dict(rows[0])
    cols = columns or list(first.keys())

    table = Table(title=title, show_header=True, header_style="bold cyan")
    for c in cols:
        table.add_column(c)
    for r in rows:
        d = _row_dict(r)
        table.add_row(*[_format_cell(d.get(c)) for c in cols])
    console.print(table)


def _format_cell(v: Any) -> str:
    if v is None:
        return "-"
    if isinstance(v, bool):
        return "✓" if v else " "
    if isinstance(v, (list, tuple)):
        if not v:
            return "-"
        if all(isinstance(x, (str, int, float)) for x in v):
            return ", ".join(str(x) for x in v)
        return f"[{len(v)}]"
    if isinstance(v, dict):
        return f"{{{len(v)} keys}}"
    s = str(v)
    return s if len(s) < 80 else s[:77] + "..."


def print_tree(label: str, *, build: Any) -> None:
    """``build`` は ``(tree: Tree) -> None`` のコールバック。"""
    console = stdout_console()
    tree = Tree(label)
    build(tree)
    console.print(tree)
