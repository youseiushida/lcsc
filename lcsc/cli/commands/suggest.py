"""``lcsc suggest <verb>`` — オートコンプリート。"""
from __future__ import annotations

import typer
from ..error_wrap import LcscTyper

from ..context import CliContext
from ..output import print_json, print_table

app = LcscTyper(help="Autocomplete (LCSC /search/v2/pre).", no_args_is_help=True)


@app.command("get")
def suggest_get(
    ctx: typer.Context,
    keyword: str = typer.Argument(..., help="Search keyword (>=2 chars)."),
    legacy: bool = typer.Option(
        False, "--legacy",
        help="Use legacy v1 suggest endpoint (less informative).",
    ),
) -> None:
    """Return typed suggestions (Category / Manufacturer / Query / MPN)."""
    cctx: CliContext = ctx.obj
    client = cctx.client()
    if legacy:
        result = client.suggest.v1(keyword)
        if cctx.json_mode:
            print_json(result)
        else:
            rows = [
                {"type": t, "items": ", ".join(map(str, items[:5]))}
                for t, items in result.items()
            ]
            print_table(rows, columns=["type", "items"], title=f"Suggest (v1): {keyword!r}")
        return

    groups = client.suggest.v2(keyword)
    if cctx.json_mode:
        print_json(groups)
        return
    rows: list[dict[str, str]] = []
    for g in groups:
        for it in g.result_list:
            rows.append({"type": g.type, "key": it.key, "value": it.value})
    print_table(rows, columns=["type", "key", "value"],
                title=f"Suggest: {keyword!r}")
