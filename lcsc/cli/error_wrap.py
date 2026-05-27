"""``LcscError`` / ``ValueError`` を ``typer.Exit(exit_code)`` に自動変換する decorator。

各コマンド関数を素朴に書きつつ、原則 2 の exit code taxonomy を統一して適用するための仕掛け。
"""
from __future__ import annotations

import functools
from typing import Any, Callable

import typer

from lcsc.errors import LcscError

from .exit_codes import exit_code_for
from .output import print_error


def with_error_handling(func: Callable[..., Any]) -> Callable[..., Any]:
    """``LcscError`` / ``ValueError`` を stderr 出力 + ``typer.Exit`` に置換。"""
    @functools.wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        try:
            return func(*args, **kwargs)
        except typer.Exit:
            raise
        except typer.BadParameter:
            raise
        except (LcscError, ValueError) as e:
            print_error(str(e))
            raise typer.Exit(code=exit_code_for(e)) from e

    return wrapper


class LcscTyper(typer.Typer):
    """``command()`` / ``callback()`` 登録時に自動で ``with_error_handling`` を巻く。"""

    def command(self, *args: Any, **kwargs: Any):  # type: ignore[override]
        outer = super().command(*args, **kwargs)

        def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
            wrapped = with_error_handling(func)
            return outer(wrapped)

        return decorator
