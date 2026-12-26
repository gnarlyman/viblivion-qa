"""The switches of the fight code that were measured to be better. They belong to the code, not to one way of
starting: sessions from the web page fought without them (AI-627)."""

from __future__ import annotations

import json
import os
from pathlib import Path


def load(code: Path | None = None) -> dict[str, str]:
    code = code or Path(__file__).resolve().parents[3]
    try:
        return json.loads((code / "knowledge" / "duel" / "settings.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def apply() -> None:
    """For this process, before the fight code is loaded. What is set already stays."""
    for name, value in load().items():
        os.environ.setdefault(name, value)
