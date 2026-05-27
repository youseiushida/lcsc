"""``lcsc feedback <verb>`` — 原則 10 (two-way I/O / feedback channel)。

エージェントが摩擦を上流に届けるための明示的チャネル。
- ローカルには JSONL で保存 (``~/.lcsc/feedback.jsonl``)
- ``LCSC_FEEDBACK_ENDPOINT`` 環境変数があれば追加で POST
"""
from __future__ import annotations

import json
import os
import socket
import sys
import time
from pathlib import Path

import httpx
import typer
from ..error_wrap import LcscTyper

from lcsc import __version__

from ..context import CliContext
from ..output import print_error, print_info, print_json, print_table

app = LcscTyper(help="Record local feedback (and optionally POST upstream).",
                  no_args_is_help=True)

FEEDBACK_ENDPOINT_ENV = "LCSC_FEEDBACK_ENDPOINT"


def _feedback_path() -> Path:
    return Path(os.environ.get("LCSC_FEEDBACK_FILE",
                                str(Path.home() / ".lcsc" / "feedback.jsonl")))


@app.command("send")
def feedback_send(
    ctx: typer.Context,
    message: str = typer.Argument(..., help="Free-form feedback message."),
    tag: list[str] = typer.Option(
        None, "--tag", "-t",
        help="Optional categorization tags (repeatable). e.g., -t schema-drift",
    ),
) -> None:
    """Record feedback locally; POST upstream if endpoint is configured."""
    cctx: CliContext = ctx.obj
    entry = {
        "ts": int(time.time()),
        "iso_ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "host": socket.gethostname(),
        "lcsc_version": __version__,
        "python": sys.version.split()[0],
        "message": message,
        "tags": list(tag or []),
    }

    path = _feedback_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    upstream_status: int | None = None
    endpoint = os.environ.get(FEEDBACK_ENDPOINT_ENV)
    if endpoint:
        try:
            r = httpx.post(endpoint, json=entry, timeout=10)
            upstream_status = r.status_code
        except httpx.HTTPError as e:
            upstream_status = -1
            print_error(f"upstream POST failed: {e}")

    if cctx.json_mode:
        print_json({
            "saved_to": str(path),
            "entry": entry,
            "upstream_endpoint": endpoint,
            "upstream_status": upstream_status,
        })
    else:
        msg = f"recorded → {path}"
        if upstream_status is not None:
            msg += f"  upstream={upstream_status}"
        print_info(msg)


@app.command("list")
def feedback_list(
    ctx: typer.Context,
    limit: int = typer.Option(20, "--limit", "-n", min=1, max=1000),
) -> None:
    """Show recent local feedback entries."""
    cctx: CliContext = ctx.obj
    path = _feedback_path()
    if not path.exists():
        if cctx.json_mode:
            print_json([])
        else:
            print_info(f"no feedback yet ({path})")
        return
    lines = path.read_text(encoding="utf-8").splitlines()
    entries = []
    for ln in lines[-limit:]:
        try:
            entries.append(json.loads(ln))
        except ValueError:
            continue
    if cctx.json_mode:
        print_json(entries)
        return
    rows = [{
        "ts": e.get("iso_ts"),
        "tags": ",".join(e.get("tags") or []) or "-",
        "message": (e.get("message") or "")[:80],
    } for e in entries]
    print_table(rows, columns=["ts", "tags", "message"],
                title=f"Feedback ({path})")


@app.command("clear")
def feedback_clear(
    ctx: typer.Context,
    force: bool = typer.Option(False, "--force"),
) -> None:
    """Wipe the local feedback log."""
    cctx: CliContext = ctx.obj
    if not force:
        print_error("refusing to clear without --force")
        raise typer.Exit(code=22)
    path = _feedback_path()
    if path.exists():
        path.unlink()
    if cctx.json_mode:
        print_json({"cleared": str(path)})
    else:
        print_info(f"cleared {path}")
