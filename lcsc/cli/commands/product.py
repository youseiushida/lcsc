"""``lcsc product <verb>`` — 商品リスト / 詳細 / フィルタ。"""
from __future__ import annotations

from typing import Optional

import typer
from ..error_wrap import LcscTyper

from lcsc.api.product import MAX_PAGE_SIZE

from ..context import CliContext
from ..output import (
    print_info,
    print_json,
    print_table,
    print_truncation_hint,
)

app = LcscTyper(help="Product list / detail / filter groups.", no_args_is_help=True)


# 原則 6: sort_field の有効値を choices で示し、原則 3 でエラーに enumerate
SORT_FIELDS = ["price", "stock", "brand", "model", "encapStandard", "productArrange"]


def _parse_param_map(items: list[str]) -> dict[str, list[str]]:
    """``--param Key=Value`` を ``{"Key": ["Value", ...]}`` に。"""
    out: dict[str, list[str]] = {}
    for item in items:
        if "=" not in item:
            raise typer.BadParameter(
                f"--param expects KEY=VALUE (got: {item!r})"
            )
        k, v = item.split("=", 1)
        out.setdefault(k.strip(), []).append(v.strip())
    return out


@app.command("list")
def product_list(
    ctx: typer.Context,
    catalog: list[int] = typer.Option(
        None, "--catalog", "-c",
        help="Catalog IDs (repeatable). OR-combined.",
    ),
    keyword: Optional[str] = typer.Option(None, "--keyword", "-k"),
    global_keyword: Optional[str] = typer.Option(None, "--global-keyword"),
    brand: list[str] = typer.Option(
        None, "--brand", "-b",
        help="Brand IDs (repeatable). OR-combined.",
    ),
    encap: list[str] = typer.Option(
        None, "--encap",
        help="Package names (repeatable). e.g., 0603, SOIC-8.",
    ),
    param: list[str] = typer.Option(
        None, "--param", "-p",
        help='Param filter as KEY=VALUE (repeatable). e.g., -p "Tolerance=±1%".',
    ),
    arrange: list[str] = typer.Option(
        None, "--arrange",
        help="Productarrange (repeatable). e.g., 'Tape & Reel (TR)', Bag-packed.",
    ),
    in_stock: bool = typer.Option(False, "--in-stock"),
    deals_only: bool = typer.Option(False, "--deals-only"),
    asian_brand: bool = typer.Option(False, "--asian-brand"),
    environment_only: bool = typer.Option(False, "--rohs"),
    other_suppliers: bool = typer.Option(False, "--other-suppliers"),
    sort_field: Optional[str] = typer.Option(
        None, "--sort-field",
        help=f"Sort field. Valid: {', '.join(SORT_FIELDS)}",
    ),
    sort_type: str = typer.Option(
        "desc", "--sort-type",
        help="Sort direction. Valid: asc, desc.",
    ),
    page: int = typer.Option(1, "--page", min=1),
    limit: int = typer.Option(
        20, "--limit", "-n", min=1, max=MAX_PAGE_SIZE,
        help=f"Page size (max {MAX_PAGE_SIZE}). LCSC totalRow cap is 5000.",
    ),
    fetch_all: bool = typer.Option(
        False, "--all",
        help="Iterate every page (still bounded by LCSC 5000-row cap).",
    ),
) -> None:
    """List products with optional filters."""
    cctx: CliContext = ctx.obj
    client = cctx.client()

    # 原則 3: enum 値を厳密チェック
    if sort_field is not None and sort_field not in SORT_FIELDS:
        raise typer.BadParameter(
            f"--sort-field must be one of {SORT_FIELDS} (got {sort_field!r})"
        )
    if sort_type not in ("asc", "desc"):
        raise typer.BadParameter(
            f"--sort-type must be one of ['asc', 'desc'] (got {sort_type!r})"
        )

    # profile defaults
    if not catalog:
        catalog = cctx.profile.get("catalog_ids") or []
    if not brand:
        brand = cctx.profile.get("brand_ids") or []
    if not in_stock:
        in_stock = bool(cctx.profile.get("in_stock", False))
    if not environment_only:
        environment_only = bool(cctx.profile.get("environment_only", False))
    if not asian_brand:
        asian_brand = bool(cctx.profile.get("asian_brand", False))
    if not limit:
        limit = int(cctx.profile.get("page_size") or 20)

    common_kwargs = dict(
        catalog_ids=list(catalog or []),
        keyword=keyword or "",
        global_keyword=global_keyword or "",
        brand_ids=list(brand or []),
        encap_values=list(encap or []),
        product_arrange_list=list(arrange or []),
        param_map=_parse_param_map(param or []),
        in_stock=in_stock,
        other_suppliers=other_suppliers,
        asian_brand=asian_brand,
        deals_only=deals_only,
        environment_only=environment_only,
        sort_field=sort_field, sort_type=sort_type,
    )

    if fetch_all:
        items = list(client.product.iter_all(page_size=MAX_PAGE_SIZE, **common_kwargs))
        if cctx.json_mode:
            print_json([p.model_dump(by_alias=False) for p in items])
        else:
            rows = [{
                "code": p.product_code, "model": p.product_model,
                "brand": p.brand_name_en, "package": p.encap_standard,
                "stock": p.stock_number,
            } for p in items]
            print_table(rows, columns=["code", "model", "brand", "package", "stock"])
        return

    page_obj = client.product.list(page=page, page_size=limit, **common_kwargs)
    if cctx.json_mode:
        print_json(page_obj)
        return
    rows = [{
        "code": p.product_code, "model": p.product_model,
        "brand": p.brand_name_en, "package": p.encap_standard,
        "stock": p.stock_number,
    } for p in page_obj]
    print_table(rows, columns=["code", "model", "brand", "package", "stock"],
                title=f"Page {page_obj.curr_page}/{page_obj.total_page}")
    print_truncation_hint(shown=len(page_obj), total=page_obj.total_row,
                          flag_hint="--limit (or --all)")


@app.command("get")
def product_get(
    ctx: typer.Context,
    product_code: str = typer.Argument(..., help="LCSC code (e.g., C475897)."),
    product_id: Optional[int] = typer.Option(
        None, "--product-id",
        help="If known, use JSON API directly (faster). Otherwise HTML fallback.",
    ),
) -> None:
    """Get a single product's full detail (62 fields)."""
    cctx: CliContext = ctx.obj
    client = cctx.client()
    if product_id is not None:
        p = client.product.detail(product_code, product_id)
    else:
        p = client.product.detail_by_code(product_code)
    if cctx.json_mode:
        print_json(p)
        return
    # human view: 1 行表 + spec
    first = p.product_price_list[0] if p.product_price_list else None
    print_table([{
        "code": p.product_code,
        "model": p.product_model,
        "name": p.product_name_en,
        "brand": p.brand_name_en,
        "category": p.catalog_name,
        "package": p.encap_standard,
        "stock": p.stock_number,
        "price@1": f"${first.usd_price}" if first else "-",
        "datasheet": p.pdf_url or "-",
    }], title=f"Product {p.product_code}")
    if p.param_vo_list:
        print_info(f"specs ({len(p.param_vo_list)}):")
        print_table(
            [{"name": s.param_name_en or s.param_name,
              "value": s.param_value_en or s.param_value} for s in p.param_vo_list],
            columns=["name", "value"],
        )


@app.command("filters")
def product_filters(
    ctx: typer.Context,
    catalog: list[int] = typer.Option(
        ..., "--catalog", "-c",
        help="Catalog IDs (required, at least one).",
    ),
    brand: list[str] = typer.Option(None, "--brand", "-b"),
    encap: list[str] = typer.Option(None, "--encap"),
    keyword: Optional[str] = typer.Option(None, "--keyword"),
) -> None:
    """Show available filter options (packages, manufacturers, param attrs)."""
    cctx: CliContext = ctx.obj
    client = cctx.client()
    pg = client.product.param_groups(
        catalog_ids=list(catalog),
        brand_ids=list(brand or []),
        encap_values=list(encap or []),
        keyword=keyword or "",
    )
    if cctx.json_mode:
        print_json(pg)
        return
    print_info(f"totalCount={pg.total_count}")
    print_table(
        [{"name": n, "kind": "package"} for n in pg.packages()[:30]] +
        [{"name": f"[{i}] {n}", "kind": "manufacturer"}
         for i, n in pg.manufacturers()[:30]],
        columns=["kind", "name"],
        title=f"Filters (catalog={list(catalog)})",
    )
    print_info(f"dynamic attrs ({len(pg.param_name_value_map)}):")
    attr_rows = [
        {"attr": name,
         "values": ", ".join(d.name for d in pmap.param_detail_list[:5]) +
                   ("..." if len(pmap.param_detail_list) > 5 else "")}
        for name, pmap in list(pg.param_name_value_map.items())[:30]
    ]
    print_table(attr_rows, columns=["attr", "values"])
