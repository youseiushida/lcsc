"""``lcsc home <verb>`` — ホーム/補助情報。"""
from __future__ import annotations

import typer
from ..error_wrap import LcscTyper

from ..context import CliContext
from ..output import print_json, print_table

app = LcscTyper(help="Home/auxiliary info (popular, currencies, languages).",
                  no_args_is_help=True)


@app.command("popular")
def home_popular(ctx: typer.Context) -> None:
    """List 18 popular products."""
    cctx: CliContext = ctx.obj
    items = cctx.client().home.popular_products()
    if cctx.json_mode:
        print_json(items)
        return
    rows = [{
        "code": p.product_code, "model": p.product_model,
        "brand": p.brand_name_en,
        "category": p.catalog_name_en, "stock": p.stock_number,
    } for p in items]
    print_table(rows, columns=["code", "model", "brand", "category", "stock"],
                title="Popular")


@app.command("currencies")
def home_currencies(ctx: typer.Context) -> None:
    """List supported currencies."""
    cctx: CliContext = ctx.obj
    curs = cctx.client().home.currencies()
    if cctx.json_mode:
        print_json(curs)
        return
    print_table(curs, columns=["currencyCode", "currencySymbol", "currencyName"])


@app.command("languages")
def home_languages(ctx: typer.Context) -> None:
    """List supported languages."""
    cctx: CliContext = ctx.obj
    langs = cctx.client().home.languages()
    if cctx.json_mode:
        print_json(langs)
        return
    print_table(langs, columns=["lang", "language", "wmscstatus"])
