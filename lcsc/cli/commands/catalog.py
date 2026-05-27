"""``lcsc category <verb>`` — カテゴリツリー / パンくず。

Noun は LCSC UI 表記の "category" を採用 (内部 ``catalog_id`` と同一空間)。
"""
from __future__ import annotations

import typer
from ..error_wrap import LcscTyper

from lcsc.models import CategoryNode

from ..context import CliContext
from ..output import print_json, print_table, print_tree

app = LcscTyper(help="Category tree / breadcrumb.", no_args_is_help=True)


@app.command("list")
def category_list(
    ctx: typer.Context,
    master: bool = typer.Option(
        False, "--master",
        help="Use master /product/category/tree (40 tops) instead of /home/category (16 tops).",
    ),
) -> None:
    """List top-level categories."""
    cctx: CliContext = ctx.obj
    client = cctx.client()
    if master:
        tops = client.catalog.master_tree()
        if cctx.json_mode:
            print_json(tops)
            return
        rows = [{
            "id": t.category_id, "name": t.category_name_en,
            "code": t.en_category_code, "children": len(t.children_list),
        } for t in tops]
        print_table(rows, columns=["id", "name", "code", "children"],
                    title="Master tree (40 tops)")
    else:
        tops = client.catalog.home_tree()
        if cctx.json_mode:
            print_json(tops)
            return
        rows = [{
            "id": t.category_id, "name": t.category_name_en,
            "products": t.product_number, "children": len(t.child_category_list),
        } for t in tops]
        print_table(rows, columns=["id", "name", "products", "children"],
                    title="Home tree (16 tops)")


@app.command("tree")
def category_tree(
    ctx: typer.Context,
    root: int = typer.Option(
        ..., "--root",
        help="Root category ID (e.g., 17 = ICs).",
    ),
    max_depth: int = typer.Option(3, "--max-depth", min=1, max=5),
) -> None:
    """Show a category sub-tree from the home tree."""
    cctx: CliContext = ctx.obj
    client = cctx.client()
    tops = client.catalog.home_tree()
    node = next((n for n in tops if n.category_id == root), None)
    if node is None:
        raise typer.BadParameter(
            f"--root {root} not found in home tree. "
            f"Valid top IDs: {sorted(n.category_id for n in tops)}"
        )
    if cctx.json_mode:
        print_json(node)
        return

    def build(t):
        def _add(parent_tree, n: CategoryNode, depth: int):
            label = f"[{n.category_id}] {n.category_name_en}"
            if n.product_number is not None:
                label += f" ({n.product_number} products)"
            sub = parent_tree.add(label)
            if depth < max_depth:
                for c in n.child_category_list:
                    _add(sub, c, depth + 1)
        for c in node.child_category_list:
            _add(t, c, 1)

    print_tree(
        f"[{node.category_id}] {node.category_name_en}",
        build=build,
    )


@app.command("breadcrumb")
def category_breadcrumb(
    ctx: typer.Context,
    catalog_id: int = typer.Argument(..., help="Catalog ID to look up."),
) -> None:
    """Show parent breadcrumb of a catalog."""
    cctx: CliContext = ctx.obj
    client = cctx.client()
    crumbs = client.catalog.parent_breadcrumb(catalog_id)
    if cctx.json_mode:
        print_json(crumbs)
        return
    rows = [{"id": c.get("categoryId"), "name": c.get("categoryNameEn")}
            for c in crumbs]
    print_table(rows, columns=["id", "name"], title=f"Breadcrumb of {catalog_id}")
