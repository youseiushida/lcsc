"""``lcsc agent-context`` — 原則 7 (Three-layer introspection) の第 2 層。

versioned JSON で CLI 構造とエージェント向けメタデータを出す。
"""
from __future__ import annotations

import json

import typer

from lcsc import __version__

from ..exit_codes import EXIT_CODE_TABLE
from ..profile import PROFILE_FIELDS, PROFILE_FILE, ProfileStore

# 破壊的変更時にインクリメント (エージェントはこれを見て対応バージョンを判断)
AGENT_CONTEXT_SCHEMA_VERSION = "1"


def _walk_click_command(cmd, name: str | None = None) -> dict:
    """Click/Typer のコマンドツリーを JSON 化 (Group/Command 判定は duck-type)。"""
    name = name or cmd.name or ""
    out: dict = {
        "name": name,
        "help": (cmd.help or "").strip(),
    }
    # duck-type: Group/MultiCommand は list_commands / get_command を持つ
    is_group = hasattr(cmd, "list_commands") and hasattr(cmd, "get_command")
    if is_group:
        out["kind"] = "group"
        out["subcommands"] = {
            sub: _walk_click_command(cmd.get_command(None, sub), sub)
            for sub in sorted(cmd.list_commands(None))
        }
    else:
        out["kind"] = "command"
        out["params"] = [_describe_param(p) for p in cmd.params]
    return out


def _describe_param(p) -> dict:
    pt = p.type
    type_name = getattr(pt, "name", type(pt).__name__)
    # duck-type: Option は ``param_type_name == "option"`` を持つ
    is_option = getattr(p, "param_type_name", "") == "option"
    info: dict = {
        "name": p.name,
        "param_decls": list(getattr(p, "opts", []) or []) +
                       list(getattr(p, "secondary_opts", []) or []),
        "kind": "option" if is_option else "argument",
        "type": type_name,
        "required": bool(getattr(p, "required", False)),
        "multiple": bool(getattr(p, "multiple", False)),
        "default": _safe_default(p.default),
        "help": (getattr(p, "help", "") or "").strip(),
    }
    if hasattr(pt, "choices"):
        info["choices"] = list(pt.choices)
    return info


def _safe_default(v):
    """JSON 化できない default は文字列に。"""
    try:
        json.dumps(v)
        return v
    except (TypeError, ValueError):
        return repr(v)


def agent_context_cmd(ctx: typer.Context) -> None:
    """Print versioned JSON describing the CLI surface (for agents).

    Always JSON, regardless of ``--json`` flag (this command's sole purpose).
    """
    from ..app import app as cli_app  # 循環回避
    root_click = typer.main.get_command(cli_app)
    payload = {
        "schema_version": AGENT_CONTEXT_SCHEMA_VERSION,
        "library_version": __version__,
        "name": "lcsc",
        "description": (root_click.help or "").strip(),
        "principles_followed": [
            "non_interactive_default",
            "json_everywhere",
            "errors_enumerate_valid_values",
            "safe_retries_explicit_mutations",
            "bounded_responses",
            "cross_cli_vocabulary",
            "three_layer_introspection",
            "persistent_identity_profiles",
            "two_way_io_deliver_and_feedback",
        ],
        "exit_codes": EXIT_CODE_TABLE,
        "profile": {
            "path": str(PROFILE_FILE),
            "fields": PROFILE_FIELDS,
            "active": ProfileStore.load().active,
            "available": ProfileStore.load().list_names(),
        },
        "deliver_schemes": [
            {"scheme": "stdout",  "description": "Write raw bytes to stdout."},
            {"scheme": "file:<path>", "description": "Atomic write to local file ({code} placeholder supported)."},
            {"scheme": "webhook:<url>", "description": "POST as application/pdf to URL."},
        ],
        "feedback": {
            "local_path": "~/.lcsc/feedback.jsonl",
            "upstream_env": "LCSC_FEEDBACK_ENDPOINT",
        },
        "commands": _walk_click_command(root_click, "lcsc")["subcommands"],
        "limits": {
            "page_size_max": 100,
            "total_row_cap": 5000,
            "valid_sort_fields_product_list": [
                "price", "stock", "brand", "model",
                "encapStandard", "productArrange",
            ],
            "valid_sort_fields_third": [
                "stock", "price", "brand", "model",
                "encapStandard", "productArrange",
            ],
        },
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
