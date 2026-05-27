"""``lcsc search <keyword>`` — 高レベル検索 (5 シーン自動分岐)。"""
from __future__ import annotations

import typer

from ..context import CliContext
from ..output import print_info, print_json, print_table


def search_cmd(
    ctx: typer.Context,
    keyword: str = typer.Argument(..., help="Search keyword."),
    no_detail: bool = typer.Option(
        False, "--no-detail",
        help="Skip fetching full product detail on REDIRECT_PRODUCT_DETAIL.",
    ),
    limit: int = typer.Option(
        25, "--limit",
        help="Page size when scene is FULL_MATCH with top results (max 100).",
        min=1, max=100,
    ),
) -> None:
    """High-level search; auto-dispatches between 5 LCSC scenes.

    Scenes:
      - REDIRECT_PRODUCT_DETAIL → single product
      - REDIRECT_BRAND_DETAIL   → brand metadata
      - FULL_MATCH (exact)      → single product
      - FULL_MATCH (topResults) → product list
      - PARTIAL_MATCH           → candidate brands
      - NO_RESULT               → empty
    """
    cctx: CliContext = ctx.obj
    client = cctx.client()
    result = client.search(keyword, list_page_size=limit,
                           fetch_full_detail=not no_detail)

    if cctx.json_mode:
        # SearchResult をフラットに dump
        payload = {
            "kind": result.kind,
            "scene": result.scene.value,
            "keyword": result.keyword,
            "product": result.product.model_dump(by_alias=False) if result.product else None,
            "product_list": result.product_list.model_dump(by_alias=False) if result.product_list else None,
            "catalog_id": result.catalog_id,
            "brand": result.brand.model_dump(by_alias=False) if result.brand else None,
            "candidate_brands": [b.model_dump(by_alias=False) for b in result.candidate_brands],
        }
        print_json(payload)
        return

    # 人間向け
    if result.kind == "product":
        p = result.product
        print_info(f"scene={result.scene.value} (single product)")
        first_price = p.product_price_list[0] if p.product_price_list else None
        print_table([{
            "code": p.product_code,
            "model": p.product_model,
            "brand": p.brand_name_en,
            "package": p.encap_standard,
            "stock": p.stock_number,
            "price@1": f"${first_price.usd_price}" if first_price else "-",
            "datasheet": p.pdf_url or "-",
        }], title=f"{p.product_code}")
        return
    if result.kind == "product_list":
        pl = result.product_list
        print_info(f"scene={result.scene.value} (catalog={result.catalog_id}, "
                   f"totalRow={pl.total_row})")
        rows = [{
            "code": p.product_code, "model": p.product_model,
            "brand": p.brand_name_en, "package": p.encap_standard,
            "stock": p.stock_number,
        } for p in pl]
        print_table(rows, columns=["code", "model", "brand", "package", "stock"])
        return
    if result.kind == "brand":
        b = result.brand
        print_table([{
            "brand_id": b.brand_id, "name": b.brand_name_en,
            "level": b.brand_level, "asian": b.is_asian_brand,
            "catalogs": len(b.catalog_vos),
        }], title=f"Brand: {b.brand_name_en}")
        return
    if result.kind == "partial":
        rows = [{"brand_id": b.brand_id, "name": b.brand_name_en,
                 "products": b.product_num} for b in result.candidate_brands[:20]]
        print_info(f"scene=PARTIAL_MATCH ({len(result.candidate_brands)} candidate brands)")
        print_table(rows, columns=["brand_id", "name", "products"])
        return
    # empty
    print_info(f"scene={result.scene.value} (no results)")
