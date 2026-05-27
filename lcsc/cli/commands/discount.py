"""``lcsc discount <verb>`` — 割引/ホット商品。"""
from __future__ import annotations

import typer
from ..error_wrap import LcscTyper

from ..context import CliContext
from ..output import print_json, print_table

app = LcscTyper(help="Discount / hot products.", no_args_is_help=True)


@app.command("list")
def discount_list(
    ctx: typer.Context,
    hot_only: bool = typer.Option(
        False, "--hot",
        help="Hot products only (instead of all discount items).",
    ),
    catalog: list[int] = typer.Option(None, "--catalog", "-c"),
    limit: int = typer.Option(16, "--limit", "-n", min=1, max=100),
    page: int = typer.Option(1, "--page", min=1),
) -> None:
    """List hot / discount products."""
    cctx: CliContext = ctx.obj
    page_obj = cctx.client().discount.list(
        hot_only=hot_only,
        catalog_ids=list(catalog or []) or None,
        page=page, page_size=limit,
    )
    if cctx.json_mode:
        print_json(page_obj)
        return
    rows = [{
        "code": p.product_code, "model": p.product_model,
        "brand": p.brand_name_en, "stock": p.stock_number,
    } for p in page_obj]
    print_table(rows, columns=["code", "model", "brand", "stock"],
                title=f"Discount ({'hot' if hot_only else 'all'})")


@app.command("filters")
def discount_filters(ctx: typer.Context) -> None:
    """Show categories/manufacturers available in discount catalog."""
    cctx: CliContext = ctx.obj
    res = cctx.client().discount.param_groups()
    if cctx.json_mode:
        print_json(res)
        return
    cat = res.get("Category", [])[:20]
    mfg = res.get("Manufacturer", [])[:20]
    print_table([{"kind": "category", "id": c.get("id"), "name": c.get("name")}
                 for c in cat] +
                [{"kind": "manufacturer", "id": m.get("id"), "name": m.get("name")}
                 for m in mfg],
                columns=["kind", "id", "name"])
