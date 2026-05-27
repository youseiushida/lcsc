"""ルート Typer アプリ。

サブコマンドのマウントと、グローバルフラグ (``--json`` / ``--profile`` / ``--quiet``)
の処理。例外 → exit code 変換。
"""
from __future__ import annotations

import sys
from typing import Optional

import typer

from lcsc import __version__
from lcsc.errors import LcscError

from .context import CliContext
from .error_wrap import with_error_handling
from .exit_codes import exit_code_for
from .output import print_error

# サブコマンドはここでインポート/マウント
from .commands import (
    agent_context as cmd_agent_context,
    brand as cmd_brand,
    catalog as cmd_catalog,
    datasheet as cmd_datasheet,
    discount as cmd_discount,
    feedback as cmd_feedback,
    home as cmd_home,
    product as cmd_product,
    profile as cmd_profile,
    search as cmd_search,
    suggest as cmd_suggest,
    third as cmd_third,
)

app = typer.Typer(
    name="lcsc",
    help=(
        "LCSC Electronics CLI. Agent-friendly (Trevin's 10 principles): "
        "`<noun> <verb>` commands, `--json` everywhere, stable exit codes."
    ),
    no_args_is_help=True,
    rich_markup_mode="rich",
    add_completion=True,
    pretty_exceptions_enable=False,  # 自前で例外整形
    context_settings={"help_option_names": ["-h", "--help"]},
)


# ---------------------------------------------------------------------------
# Subcommand mount
# ---------------------------------------------------------------------------

app.add_typer(cmd_suggest.app, name="suggest")
app.command(name="search")(with_error_handling(cmd_search.search_cmd))
app.add_typer(cmd_product.app, name="product")
app.add_typer(cmd_catalog.app, name="category")  # noun: category (UI 慣習)
app.add_typer(cmd_brand.app, name="brand")
app.add_typer(cmd_third.app, name="third")
app.add_typer(cmd_discount.app, name="discount")
app.add_typer(cmd_home.app, name="home")
app.add_typer(cmd_datasheet.app, name="datasheet")
app.add_typer(cmd_profile.app, name="profile")
app.command(name="agent-context")(with_error_handling(cmd_agent_context.agent_context_cmd))
app.add_typer(cmd_feedback.app, name="feedback")


def _version_callback(value: bool) -> None:
    if value:
        # stdout に 1 行
        typer.echo(__version__)
        raise typer.Exit()


@app.callback()
def root(
    ctx: typer.Context,
    json_: bool = typer.Option(
        False, "--json",
        help="Emit machine-readable JSON to stdout (no tables, no colors).",
    ),
    quiet: bool = typer.Option(
        False, "-q", "--quiet",
        help="Suppress non-essential stderr output.",
    ),
    profile: Optional[str] = typer.Option(
        None, "--profile",
        help="Profile name to load (overrides `active` in ~/.lcsc/profiles.json).",
    ),
    version: Optional[bool] = typer.Option(
        None, "--version",
        callback=_version_callback, is_eager=True,
        help="Show version and exit.",
    ),
) -> None:
    """グローバルフラグの処理。``ctx.obj`` を初期化。"""
    cctx = CliContext(
        json_mode=json_,
        quiet=quiet,
        profile_name=profile,
    )
    ctx.obj = cctx
    ctx.call_on_close(cctx.close)


# ---------------------------------------------------------------------------
# 例外 → exit code
# ---------------------------------------------------------------------------


def _run() -> int:
    """``main()`` から呼ぶ実体。"""
    try:
        app(standalone_mode=False)
        return 0
    except typer.Exit as e:
        return e.exit_code if e.exit_code is not None else 0
    except typer.BadParameter as e:
        # typer はデフォルトで usage を整形してくれる
        print_error(str(e))
        return 2
    except LcscError as e:
        print_error(str(e))
        return exit_code_for(e)
    except (KeyboardInterrupt, BrokenPipeError):
        return 130
    except Exception as e:  # pragma: no cover (last-resort)
        print_error(f"unexpected: {type(e).__name__}: {e}")
        return 1


# typer の app() を直接呼ぶと sys.exit するので、main は _run を経由
def cli_main() -> None:
    sys.exit(_run())
