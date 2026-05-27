"""Profile (永続化された CLI デフォルト) — 原則 9。

``~/.lcsc/profiles.json`` に保存。スキーマ:

    {
      "version": 1,
      "active": "default",
      "profiles": {
        "default": {"currency": "USD", "language": "en"},
        "kicad-bom": {"currency": "USD", "catalog_ids": [17, 30]}
      }
    }

優先順位: ``explicit flag > env > profile > built-in default``。
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

def _default_profile_path() -> Path:
    """毎回 env を読む (テスト時に monkeypatch で差し替え可能にするため)。"""
    return Path(os.environ.get("LCSC_PROFILE_FILE",
                                str(Path.home() / ".lcsc" / "profiles.json")))


# 後方互換: 既存の import 文を壊さない読み取り専用エイリアス
def __getattr__(name):
    if name == "PROFILE_FILE":
        return _default_profile_path()
    raise AttributeError(name)

# Profile に保存できるキー (型情報も持つ; agent-context で公開)
PROFILE_FIELDS: dict[str, dict[str, Any]] = {
    "currency":        {"type": "string", "description": "Display currency code (e.g., USD, JPY)"},
    "language":        {"type": "string", "description": "Preferred language code (informational; API ignores)"},
    "catalog_ids":     {"type": "list[int]", "description": "Default catalog IDs for product searches"},
    "brand_ids":       {"type": "list[string]", "description": "Default brand IDs"},
    "in_stock":        {"type": "bool", "description": "Default to in-stock items only"},
    "environment_only": {"type": "bool", "description": "Default to RoHS-compliant items only"},
    "asian_brand":     {"type": "bool", "description": "Default to Asian brand items only"},
    "page_size":       {"type": "int", "description": "Default page size for list commands (max 100)"},
}


@dataclass
class Profile:
    name: str
    data: dict[str, Any] = field(default_factory=dict)

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)


@dataclass
class ProfileStore:
    """``~/.lcsc/profiles.json`` のラッパ。"""

    version: int = 1
    active: str = "default"
    profiles: dict[str, dict[str, Any]] = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path | None = None) -> "ProfileStore":
        path = path or _default_profile_path()
        if not path.exists():
            return cls()
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        return cls(
            version=int(raw.get("version", 1)),
            active=str(raw.get("active", "default")),
            profiles={k: dict(v) for k, v in (raw.get("profiles") or {}).items()},
        )

    def save(self, path: Path | None = None) -> Path:
        path = path or _default_profile_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(
                {"version": self.version, "active": self.active,
                 "profiles": self.profiles},
                ensure_ascii=False, indent=2,
            ),
            encoding="utf-8",
        )
        return path

    def get(self, name: str | None) -> Profile:
        """指定 name の Profile を返す (無ければ空)。"""
        if name is None:
            name = self.active
        return Profile(name=name, data=dict(self.profiles.get(name, {})))

    def set_fields(self, name: str, fields: dict[str, Any]) -> None:
        cur = self.profiles.setdefault(name, {})
        for k, v in fields.items():
            if k not in PROFILE_FIELDS:
                raise ValueError(
                    f"unknown profile field: {k!r} "
                    f"(valid: {sorted(PROFILE_FIELDS)})"
                )
            if v is None:
                cur.pop(k, None)
            else:
                cur[k] = v

    def delete(self, name: str) -> bool:
        if name not in self.profiles:
            return False
        del self.profiles[name]
        if self.active == name:
            self.active = "default"
        return True

    def list_names(self) -> list[str]:
        return sorted(self.profiles)
