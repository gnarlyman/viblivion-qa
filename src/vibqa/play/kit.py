"""The kind of armor and of weapon that suits a character: its own class and ranks say so (AI-642).

Loot, shops, storage and the goals asked for "heavy" and for "Blade", for the first characters were knights.
One in light armor would have sold what suits it and worn what does not. All of them ask here now.
"""

from __future__ import annotations

from typing import Any


def _better(session: Any, first: str, second: str) -> str:
    """The one of two skills that is a major, else the higher one, else the first."""
    saved = getattr(session, "saved_stats", None) or {}
    majors = (saved.get("custom_class") or {}).get("major_skills") or ()
    if not majors and (training := getattr(session, "training", None)) and hasattr(training, "profile"):
        majors = (training.profile(saved) or {}).get("major_skills") or ()
    if (first in majors) != (second in majors):
        return first if first in majors else second
    a, b = ((saved.get("skills") or {}).get(s) for s in (first, second))
    return second if type(a) is type(b) is int and b > a else first


def armor(session: Any) -> str:
    return _better(session, "Heavy Armor", "Light Armor")


def weapon(session: Any) -> str:
    return _better(session, "Blade", "Blunt")


def suits(session: Any, piece: Any) -> bool:
    """Whether this piece of armor is of her kind. A shield has the kind it is made of, like all else."""
    return bool(piece) and bool(piece.base) and piece.heavy == (armor(session) == "Heavy Armor")
