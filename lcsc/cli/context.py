"""グローバル CLI context (Typer 標準の ``click.Context.obj``)。

優先順位 (原則 9):
    explicit flag > env > profile > built-in default
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Optional

from lcsc import LcscClient

from .profile import Profile, ProfileStore


@dataclass
class CliContext:
    """``ctx.obj`` に格納されるルートコンテキスト。"""

    json_mode: bool = False
    quiet: bool = False
    profile_name: Optional[str] = None
    profile_store: ProfileStore = field(default_factory=ProfileStore.load)
    _client: Optional[LcscClient] = None
    _profile: Optional[Profile] = None

    # --- profile ---------------------------------------------------------

    @property
    def profile(self) -> Profile:
        if self._profile is None:
            self._profile = self.profile_store.get(self.profile_name)
        return self._profile

    def resolve(self, flag_value: Any, key: str, default: Any = None,
                env: Optional[str] = None) -> Any:
        """flag > env > profile > default で値を解決。"""
        if flag_value is not None:
            return flag_value
        if env:
            envv = os.environ.get(env)
            if envv is not None:
                return envv
        return self.profile.get(key, default)

    # --- client (lazy) ---------------------------------------------------

    def client(self) -> LcscClient:
        if self._client is None:
            self._client = LcscClient(min_interval=0.0, max_retries=2)
        return self._client

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None
