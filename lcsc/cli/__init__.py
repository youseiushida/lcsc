"""``lcsc`` CLI エントリポイント。

10 原則 (Trevin Chow 2026) に従ってデザイン:

Tier 1 (壊さない):
1. Non-interactive by default — 確認は `--force` でバイパス、TTY 検出は厳密
2. Structured, parseable output — 全コマンドに `--json`、stdout/stderr 分離、安定 exit code
3. Errors that teach, and enumerate — enum 拒否時に有効値を列挙
4. Safe retries / mutation boundaries — LCSC は読取専用なので主に `--force` のみ
5. Bounded responses — list 系は `--limit` (default 20)、truncation hint

Tier 2 (複利):
6. Cross-CLI vocabulary — `<noun> <verb>`, `get`/`list`/`search`, `--force`, `--json`
7. Three-layer introspection — `--help` / `agent-context` / (Skill は今回省略)
8. Async-aware — LCSC は同期のみで該当なし
9. Persistent identity (profiles) — `~/.lcsc/profiles.json`、CLI レベルの defaults
10. Two-way I/O — `datasheet download --deliver=stdout|file:...|webhook:...`、`feedback`
"""
from __future__ import annotations

from .app import app, cli_main


def main() -> None:
    """``[project.scripts]`` のエントリポイント (sys.exit する)。"""
    cli_main()


__all__ = ["app", "main", "cli_main"]
