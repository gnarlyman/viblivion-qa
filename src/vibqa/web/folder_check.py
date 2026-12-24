"""Folder checks for the Settings page. A sleeping or missing drive must not hang it."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout

from fastapi import HTTPException

_TIMEOUT_S = 8.0
_checks = ThreadPoolExecutor(2, thread_name_prefix="folder-check")


def folder_call(function: Callable[[str], dict], text: str) -> dict:
    """`{"ok": bool, "message": …}` from `function`, or the reason why it could not tell."""
    try:
        return _checks.submit(function, text).result(_TIMEOUT_S)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    except FutureTimeout:
        return {"ok": False, "message": "This location did not answer in time."}
    except OSError as exc:
        return {"ok": False, "message": f"Cannot write there: {exc.strerror or exc}."}
