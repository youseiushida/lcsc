"""``lcsc datasheet <verb>`` — PDF データシート取得。

原則 10 (Two-way I/O):
- ``--deliver=stdout|file:./out.pdf|webhook:https://...`` で出力先を CLI が運ぶ
- 未知の scheme は構造化拒否
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

import httpx
import typer
from ..error_wrap import LcscTyper

from lcsc import LcscError

from ..context import CliContext
from ..output import print_error, print_info, print_json

app = LcscTyper(help="Download / locate datasheet PDFs.", no_args_is_help=True)


VALID_DELIVER_SCHEMES = ["stdout", "file:<path>", "webhook:<url>"]


def _parse_deliver(spec: str) -> tuple[str, str]:
    """``"file:./out.pdf"`` → ``("file", "./out.pdf")``。"""
    if spec == "stdout":
        return "stdout", ""
    for prefix in ("file:", "webhook:"):
        if spec.startswith(prefix):
            return prefix[:-1], spec[len(prefix):]
    raise typer.BadParameter(
        f"--deliver scheme must be one of: {', '.join(VALID_DELIVER_SCHEMES)} "
        f"(got {spec!r})"
    )


def _resolve_pdf_url(client, product_code: str, product_id: Optional[int]) -> str:
    """商品から pdf_url を引く。``product_id`` 不明なら HTML フォールバック。"""
    if product_id is not None:
        p = client.product.detail(product_code, product_id)
    else:
        p = client.product.detail_by_code(product_code)
    url = p.pdf_url or p.pdf_link_url
    if not url:
        raise LcscError(f"No datasheet URL for product {product_code}")
    return url


@app.command("url")
def datasheet_url(
    ctx: typer.Context,
    product_code: str = typer.Argument(..., help="LCSC code (e.g., C475897)."),
    product_id: Optional[int] = typer.Option(None, "--product-id"),
) -> None:
    """Print the resolved datasheet URL (no download)."""
    cctx: CliContext = ctx.obj
    url = _resolve_pdf_url(cctx.client(), product_code, product_id)
    if cctx.json_mode:
        print_json({"product_code": product_code, "pdf_url": url})
        return
    typer.echo(url)


@app.command("download")
def datasheet_download(
    ctx: typer.Context,
    product_code: str = typer.Argument(..., help="LCSC code (e.g., C475897)."),
    deliver: str = typer.Option(
        "file:./{code}.pdf", "--deliver",
        help=("Where to deliver the PDF. Schemes: stdout, file:<path>, "
              "webhook:<url>. ``{code}`` in file path is expanded."),
    ),
    product_id: Optional[int] = typer.Option(None, "--product-id"),
    force: bool = typer.Option(
        False, "--force",
        help="Overwrite existing file (default: refuse if file exists).",
    ),
) -> None:
    """Download a datasheet PDF (default to ./{code}.pdf)."""
    cctx: CliContext = ctx.obj
    client = cctx.client()
    scheme, target = _parse_deliver(deliver)

    url = _resolve_pdf_url(client, product_code, product_id)
    print_info(f"resolved pdf_url: {url}")

    # PDF を取得 (atomic 書き込みを意識)
    resp = client.request_raw(
        "GET", url, absolute=True, headers={"accept": "application/pdf"}
    )
    body = resp.content
    if not body.startswith(b"%PDF"):
        raise LcscError(
            f"Datasheet URL did not return a PDF (ct={resp.headers.get('content-type')!r})"
        )

    if scheme == "stdout":
        # 原則 2: バイナリは stdout buffer に直接書く (JSON モードでは禁止)
        if cctx.json_mode:
            print_error("--json with --deliver=stdout is ambiguous; pick one.",
                        hint="Use --deliver=file:path with --json, or omit --json.")
            raise typer.Exit(code=22)
        sys.stdout.buffer.write(body)
        sys.stdout.buffer.flush()
        return

    if scheme == "file":
        path = Path(target.format(code=product_code))
        if path.exists() and not force:
            print_error(f"refusing to overwrite {path} (use --force to allow)")
            raise typer.Exit(code=22)
        # atomic write: tmp → rename
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_bytes(body)
        tmp.replace(path)
        if cctx.json_mode:
            print_json({"delivered_to": f"file:{path}",
                        "bytes": len(body), "product_code": product_code})
        else:
            print_info(f"wrote {path} ({len(body)} bytes)")
        return

    # scheme == "webhook"
    try:
        whresp = httpx.post(target, content=body,
                             headers={"content-type": "application/pdf"},
                             timeout=30)
    except httpx.HTTPError as e:
        raise LcscError(f"webhook delivery failed: {e}") from e
    if cctx.json_mode:
        print_json({"delivered_to": f"webhook:{target}",
                    "status": whresp.status_code, "bytes": len(body)})
    else:
        print_info(f"POST {target} → {whresp.status_code} ({len(body)} bytes)")
