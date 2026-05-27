"""``lcsc third <verb>`` — サードパーティ流通在庫。"""
from __future__ import annotations

from typing import Optional

import typer
from ..error_wrap import LcscTyper

from lcsc.api.third import THIRD_SORT_FIELDS

from ..context import CliContext
from ..output import print_json, print_table, print_truncation_hint

app = LcscTyper(help="Third-party (waldom etc) stock.", no_args_is_help=True)


@app.command("search")
def third_search(
    ctx: typer.Context,
    keyword: str = typer.Argument(..., help="Search keyword."),
    sort_field: Optional[str] = typer.Option(
        None, "--sort-field",
        help=f"Sort field. Valid: {', '.join(sorted(THIRD_SORT_FIELDS))}",
    ),
    sort_type: str = typer.Option(
        "asc", "--sort-type",
        help="Sort direction. Valid: asc, desc.",
    ),
    page: int = typer.Option(1, "--page", min=1),
    limit: int = typer.Option(20, "--limit", "-n", min=1, max=100),
) -> None:
    """Search third-party stock by keyword."""
    cctx: CliContext = ctx.obj
    client = cctx.client()
    if sort_field is not None and sort_field not in THIRD_SORT_FIELDS:
        raise typer.BadParameter(
            f"--sort-field must be one of {sorted(THIRD_SORT_FIELDS)} "
            f"(got {sort_field!r})"
        )
    if sort_type not in ("asc", "desc"):
        raise typer.BadParameter(
            f"--sort-type must be one of ['asc', 'desc'] (got {sort_type!r})"
        )
    page_obj = client.third.search(
        keyword, page=page, page_size=limit,
        sort_field=sort_field, sort_type=sort_type,
    )
    if cctx.json_mode:
        print_json(page_obj)
        return
    rows = [{
        "lcsc": p.product_code or "-",
        "mfr_model": p.product_code_manufacturer or p.product_model,
        "brand": p.lc_order_brand_name_en or p.brand_name_en,
        "stock": p.stock_number,
        "source": p.product_source,
    } for p in page_obj]
    print_table(rows, columns=["lcsc", "mfr_model", "brand", "stock", "source"],
                title=f"Third-party: {keyword!r}")
    print_truncation_hint(shown=len(page_obj), total=page_obj.total_count)


@app.command("for-product")
def third_for_product(
    ctx: typer.Context,
    product_code: str = typer.Argument(..., help="LCSC code (e.g., C475897)."),
    limit: int = typer.Option(5, "--limit", "-n", min=1, max=100),
) -> None:
    """Show third-party stock available for a specific LCSC product."""
    cctx: CliContext = ctx.obj
    page_obj = cctx.client().third.for_product(product_code, page_size=limit)
    if cctx.json_mode:
        print_json(page_obj)
        return
    rows = [{
        "mfr_model": p.product_code_manufacturer or p.product_model,
        "brand": p.lc_order_brand_name_en or p.brand_name_en,
        "stock": p.stock_number,
        "min": p.min_packet_number,
        "source": p.product_source,
    } for p in page_obj]
    print_table(rows, columns=["mfr_model", "brand", "stock", "min", "source"],
                title=f"Third-party for {product_code}")


@app.command("has-stock")
def third_has_stock(
    ctx: typer.Context,
    product_code: str = typer.Argument(..., help="LCSC code."),
) -> None:
    """Quick boolean: does the product have third-party stock?"""
    cctx: CliContext = ctx.obj
    has = cctx.client().third.has_stock(product_code)
    if cctx.json_mode:
        print_json({"product_code": product_code, "has_third_party_stock": has})
        return
    print_table([{"product_code": product_code, "has_third_party_stock": has}])
