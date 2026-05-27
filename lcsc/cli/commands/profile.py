"""``lcsc profile <verb>`` — persistent identity (原則 9)。"""
from __future__ import annotations

from typing import Optional

import typer
from ..error_wrap import LcscTyper

from ..context import CliContext
from ..output import print_error, print_info, print_json, print_table
from ..profile import PROFILE_FIELDS, PROFILE_FILE, ProfileStore

app = LcscTyper(help="Manage persistent profiles (~/.lcsc/profiles.json).",
                  no_args_is_help=True)


@app.command("list")
def profile_list(ctx: typer.Context) -> None:
    """List saved profiles."""
    cctx: CliContext = ctx.obj
    store = cctx.profile_store
    if cctx.json_mode:
        print_json({"active": store.active, "profiles": store.profiles,
                    "path": str(PROFILE_FILE)})
        return
    rows = [{"active": "*" if n == store.active else "",
             "name": n, "fields": ", ".join(sorted(store.profiles[n]))}
            for n in store.list_names()]
    print_table(rows, columns=["active", "name", "fields"],
                title=f"Profiles ({PROFILE_FILE})")


@app.command("show")
def profile_show(
    ctx: typer.Context,
    name: Optional[str] = typer.Argument(None, help="Profile name (default: active)."),
) -> None:
    """Show a profile's stored fields."""
    cctx: CliContext = ctx.obj
    p = cctx.profile_store.get(name)
    if cctx.json_mode:
        print_json({"name": p.name, "data": p.data})
        return
    rows = [{"field": k, "value": str(v)} for k, v in p.data.items()]
    print_table(rows, columns=["field", "value"], title=f"Profile {p.name!r}")


@app.command("save")
def profile_save(
    ctx: typer.Context,
    name: str = typer.Argument(..., help="Profile name to save into."),
    currency: Optional[str] = typer.Option(None, "--currency"),
    language: Optional[str] = typer.Option(None, "--language"),
    catalog: list[int] = typer.Option(
        None, "--catalog",
        help="Default catalog IDs (repeatable; replaces existing)."),
    brand: list[str] = typer.Option(
        None, "--brand",
        help="Default brand IDs (repeatable; replaces existing)."),
    in_stock: Optional[bool] = typer.Option(None, "--in-stock/--no-in-stock"),
    rohs: Optional[bool] = typer.Option(None, "--rohs/--no-rohs"),
    asian_brand: Optional[bool] = typer.Option(None, "--asian-brand/--no-asian-brand"),
    page_size: Optional[int] = typer.Option(None, "--page-size", min=1, max=100),
) -> None:
    """Save / update a profile."""
    cctx: CliContext = ctx.obj
    store = cctx.profile_store
    updates: dict[str, object] = {}
    if currency is not None:        updates["currency"] = currency
    if language is not None:        updates["language"] = language
    if catalog:                     updates["catalog_ids"] = list(catalog)
    if brand:                       updates["brand_ids"] = list(brand)
    if in_stock is not None:        updates["in_stock"] = in_stock
    if rohs is not None:            updates["environment_only"] = rohs
    if asian_brand is not None:     updates["asian_brand"] = asian_brand
    if page_size is not None:       updates["page_size"] = page_size
    if not updates:
        print_error("nothing to save", hint=f"valid fields: {sorted(PROFILE_FIELDS)}")
        raise typer.Exit(code=22)
    store.set_fields(name, updates)
    store.save()
    if cctx.json_mode:
        print_json({"saved": name, "fields": list(updates)})
    else:
        print_info(f"saved profile {name!r} with: {list(updates)}")


@app.command("use")
def profile_use(
    ctx: typer.Context,
    name: str = typer.Argument(..., help="Profile name to set as active."),
) -> None:
    """Set the active profile (used when --profile is not given)."""
    cctx: CliContext = ctx.obj
    store = cctx.profile_store
    if name not in store.profiles:
        print_error(f"unknown profile: {name!r}",
                    hint=f"existing: {store.list_names()}")
        raise typer.Exit(code=22)
    store.active = name
    store.save()
    if cctx.json_mode:
        print_json({"active": name})
    else:
        print_info(f"active profile: {name}")


@app.command("delete")
def profile_delete(
    ctx: typer.Context,
    name: str = typer.Argument(...),
    force: bool = typer.Option(False, "--force"),
) -> None:
    """Delete a profile."""
    cctx: CliContext = ctx.obj
    store = cctx.profile_store
    if name not in store.profiles:
        print_error(f"unknown profile: {name!r}")
        raise typer.Exit(code=22)
    if not force:
        print_error(f"refusing to delete {name!r} without --force")
        raise typer.Exit(code=22)
    store.delete(name)
    store.save()
    if cctx.json_mode:
        print_json({"deleted": name})
    else:
        print_info(f"deleted profile {name!r}")
