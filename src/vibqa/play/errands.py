"""What she has set out for, kept until it is done (AI-463).

shara_after_057 and onward_try_040 both heard at Azura's shrine that Azura wants Glow Dust at dawn or dusk.
Both set out for it, were held up by a talk or a fight, and stood at the shrine again without it. The driver
sees its last eight decisions and a note, and the note says what the next step should show. So an errand has
a line of its own in the reply. It comes back with every observation and is saved with the game.
"""

from __future__ import annotations

from typing import Any

MOST_WORDS = 50
OLD = 40  # decisions after which she is asked whether it still holds
OVER = {"done", "none", "finished", "given up", "nothing"}


def _state(session: Any) -> dict[str, Any]:
    """Saved with the storage state, so it outlives a session and a reload."""
    state = getattr(session, "_stash", None)
    return state if isinstance(state, dict) else session.__dict__


def take(session: Any, said: Any) -> str | None:
    """One accepted reply. A new errand replaces the old one, "done" ends it, and nothing said keeps it."""
    state = _state(session)
    text = " ".join(said.split()[:MOST_WORDS]) if isinstance(said, str) else ""
    kept = state.get("errand")
    if text.casefold().strip(" .\"'") in OVER:
        return "done" if state.pop("errand", None) else None
    if text and text != (kept or {}).get("text"):
        state["errand"] = {"text": text, "decisions": 0}
        return text
    if kept:
        kept["decisions"] += 1
    return None


def view(session: Any) -> dict[str, Any] | None:
    """For the observation."""
    if not (kept := _state(session).get("errand")):
        return None
    out = {"errand": kept["text"], "decisions_since": kept["decisions"]}
    if kept["decisions"] >= OLD:
        out["hint"] = "Go on with it now, write it anew if something changed, or send \"done\" to drop it."
    return out
