"""``lcsc brand <verb>`` — メーカー情報。"""
from __future__ import annotations

import typer
from ..error_wrap import LcscTyper

from ..context import CliContext
from ..output import print_info, print_json, print_table

app = LcscTyper(help="Brand (manufacturer) info.", no_args_is_help=True)


@app.command("get")
def brand_get(
    ctx: typer.Context,
    brand_id: int = typer.Argument(..., help="Brand ID (e.g., 199 = Infineon/CYPRESS)."),
) -> None:
    """Get brand detail (logo, intro, level, catalogs)."""
    cctx: CliContext = ctx.obj
    client = cctx.client()
    b = client.brand.detail(brand_id)
    if cctx.json_mode:
        print_json(b)
        return
    print_table([{
        "id": b.brand_id, "name": b.brand_name_en, "level": b.brand_level,
        "asian": b.is_asian_brand, "authorized": b.is_authorized_brand,
        "logo": b.brand_image_url, "catalogs": len(b.catalog_vos),
    }], title=f"Brand {b.brand_id}")
    if b.company_intro_en:
        print_info(b.company_intro_en[:400] + ("..." if len(b.company_intro_en) > 400 else ""))
